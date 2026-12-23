"""Pod-to-pod messaging, built on PostgreSQL LISTEN/NOTIFY.

The rest of the app only uses publish() and run_subscriber().
To move to ElastiCache later, replace the inside of these two functions.
"""
import asyncio
import logging
import os

import psycopg
from prometheus_client import Gauge

log = logging.getLogger("pubsub")
CHANNELS = ("chat", "presence")
LISTENER_UP = Gauge("chat_listener_connected", "1 if this pod is listening for messages")


def publish(conn, channel: str, payload: str) -> None:
    """Send a notification. Delivered when the transaction on conn commits."""
    conn.execute("SELECT pg_notify(%s, %s)", (channel, payload))


async def run_subscriber(handler) -> None:
    """Listen forever and call `await handler(channel, payload)` for each event.

    If the connection drops, reconnect and call handler("resync", ""), because
    notifications sent in the meantime were missed.
    """
    delay = 1
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(
                os.environ["DATABASE_URL"], autocommit=True
            ) as conn:
                for channel in CHANNELS:
                    await conn.execute(f"LISTEN {channel}")
                LISTENER_UP.set(1)
                delay = 1
                await handler("resync", "")
                async for note in conn.notifies():
                    await handler(note.channel, note.payload)
        except asyncio.CancelledError:
            LISTENER_UP.set(0)
            raise
        except Exception:
            LISTENER_UP.set(0)
            log.exception("Listener lost its connection, retrying in %ss", delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)
