"""The chat room: message history, live messages over WebSocket, who is online."""
import asyncio
import json
import os
import time
import uuid
from collections import deque

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from prometheus_client import Counter, Gauge

from . import pubsub
from .auth import current_user, user_from_session
from .db import pool

router = APIRouter(prefix="/api")

MESSAGES_SENT = Counter("chat_messages_total", "Messages saved")
CONNECTED = Gauge("chat_connected_users", "WebSocket connections on this pod")
WS_REJECTED = Counter("chat_ws_rejected_total", "Rejected WebSocket connections", ["reason"])

# Browser pages allowed to open a WebSocket. Set to your real site in production.
ALLOWED_ORIGINS = {o.strip() for o in
                   os.getenv("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip()}
MAX_LEN = 2000
BURST = 10          # at most 10 messages ...
BURST_SECONDS = 10  # ... per 10 seconds, per connection
HEARTBEAT_SECONDS = 20
ONLINE_WINDOW = "60 seconds"


# ---- database helpers (synchronous, run in a thread from async code) ----

def _row(r) -> dict:
    return {"id": r[0], "username": r[1], "content": r[2], "created_at": r[3].isoformat()}


def fetch_messages(after: int | None, limit: int = 50) -> list[dict]:
    with pool.connection() as conn:
        if after is None:
            rows = conn.execute(
                "SELECT * FROM (SELECT m.id, u.username, m.content, m.created_at "
                "FROM messages m JOIN users u ON u.id = m.user_id "
                "ORDER BY m.id DESC LIMIT %s) t ORDER BY id", (limit,)).fetchall()
        else:
            rows = conn.execute(
                "SELECT m.id, u.username, m.content, m.created_at "
                "FROM messages m JOIN users u ON u.id = m.user_id "
                "WHERE m.id > %s ORDER BY m.id LIMIT 200", (after,)).fetchall()
    return [_row(r) for r in rows]


def fetch_one(message_id: int) -> dict | None:
    with pool.connection() as conn:
        r = conn.execute(
            "SELECT m.id, u.username, m.content, m.created_at "
            "FROM messages m JOIN users u ON u.id = m.user_id WHERE m.id = %s",
            (message_id,)).fetchone()
    return _row(r) if r else None


def save_message(user_id: int, content: str) -> int:
    with pool.connection() as conn:  # one transaction: save, then notify
        message_id = conn.execute(
            "INSERT INTO messages (user_id, content) VALUES (%s, %s) RETURNING id",
            (user_id, content)).fetchone()[0]
        pubsub.publish(conn, "chat", str(message_id))
    return message_id


def presence_touch(conn_id: str, user_id: int, announce: bool) -> None:
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO presence (conn_id, user_id) VALUES (%s, %s) "
            "ON CONFLICT (conn_id) DO UPDATE SET last_seen = now()", (conn_id, user_id))
        if announce:
            conn.execute("DELETE FROM presence WHERE last_seen < now() - interval '5 minutes'")
            pubsub.publish(conn, "presence", "")


def presence_leave(conn_id: str) -> None:
    with pool.connection() as conn:
        conn.execute("DELETE FROM presence WHERE conn_id = %s", (conn_id,))
        pubsub.publish(conn, "presence", "")


def online_users() -> list[str]:
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT DISTINCT u.username FROM presence p JOIN users u ON u.id = p.user_id "
            f"WHERE p.last_seen > now() - interval '{ONLINE_WINDOW}' ORDER BY 1").fetchall()
    return [r[0] for r in rows]


# ---- live delivery ----

class Hub:
    """The WebSocket connections that are open on THIS pod."""

    def __init__(self):
        self.sockets: set[WebSocket] = set()

    async def broadcast(self, data: dict) -> None:
        text = json.dumps(data)
        for ws in list(self.sockets):
            try:
                await ws.send_text(text)
            except Exception:
                self.sockets.discard(ws)


hub = Hub()


async def on_notification(channel: str, payload: str) -> None:
    """Called for every event from the other pods (and this one)."""
    if channel == "chat":
        message = await run_in_threadpool(fetch_one, int(payload))
        if message:
            await hub.broadcast({"type": "message", **message})
    elif channel == "presence":
        await hub.broadcast({"type": "presence", "users": await run_in_threadpool(online_users)})
    elif channel == "resync":
        await hub.broadcast({"type": "resync"})


# ---- endpoints ----

@router.get("/messages")
def messages(after: int | None = Query(None, ge=0), user: dict = Depends(current_user)):
    """Last 50 messages, or everything after message id `after` (used to catch up)."""
    return fetch_messages(after)


async def heartbeat(ws: WebSocket, conn_id: str, user: dict, session: str | None) -> None:
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        if not await run_in_threadpool(user_from_session, session):
            await ws.close(code=1008)  # session expired or logged out
            return
        await run_in_threadpool(presence_touch, conn_id, user["id"], False)
        await ws.send_text(json.dumps({"type": "presence",
                                       "users": await run_in_threadpool(online_users)}))


@router.websocket("/ws")
async def chat_socket(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        WS_REJECTED.labels("origin").inc()
        await ws.close(code=1008)
        return
    session = ws.cookies.get("session")
    user = await run_in_threadpool(user_from_session, session)
    if not user:
        WS_REJECTED.labels("auth").inc()
        await ws.close(code=1008)
        return

    await ws.accept()
    conn_id = str(uuid.uuid4())
    hub.sockets.add(ws)
    CONNECTED.inc()
    await run_in_threadpool(presence_touch, conn_id, user["id"], True)
    beat = asyncio.create_task(heartbeat(ws, conn_id, user, session))
    sent = deque(maxlen=BURST)
    try:
        while True:
            try:
                data = await ws.receive_json()
            except ValueError:
                continue  # not JSON, ignore
            content = str(data.get("content", "")).strip() if isinstance(data, dict) else ""
            if not content or len(content) > MAX_LEN or "\x00" in content:
                await ws.send_text(json.dumps(
                    {"type": "error", "detail": f"Messages must be 1 to {MAX_LEN} characters."}))
                continue
            now = time.monotonic()
            if len(sent) == BURST and now - sent[0] < BURST_SECONDS:
                await ws.send_text(json.dumps(
                    {"type": "error", "detail": "You are sending too fast. Wait a few seconds."}))
                continue
            sent.append(now)
            await run_in_threadpool(save_message, user["id"], content)
            MESSAGES_SENT.inc()
    except WebSocketDisconnect:
        pass
    finally:
        beat.cancel()
        hub.sockets.discard(ws)
        CONNECTED.dec()
        await run_in_threadpool(presence_leave, conn_id)
