"""Needs a running, migrated database (see README)."""
import uuid

ORIGIN = {"origin": "http://localhost:3000"}


def new_user(c):
    user = {"username": f"t_{uuid.uuid4().hex[:8]}", "password": "test-pass-123"}
    assert c.post("/api/register", json=user).status_code == 201
    assert c.post("/api/login", json=user).status_code == 200
    return user["username"]


def headers(c):
    """The test client does not send its cookies on WebSockets, so add them by hand."""
    return {**ORIGIN, "cookie": f"session={c.cookies['session']}"}


def next_of_type(ws, kind):
    while True:
        data = ws.receive_json()
        if data["type"] == kind:
            return data


def test_two_users_chat_and_history(client):
    from fastapi.testclient import TestClient
    from app.main import app
    a, b = client, TestClient(app, base_url="https://testserver")
    if True:
        name_a, name_b = new_user(a), new_user(b)
        with a.websocket_connect("/api/ws", headers=headers(a)) as wa, \
             b.websocket_connect("/api/ws", headers=headers(b)) as wb:
            wa.send_json({"content": "hello from a"})
            for ws in (wa, wb):
                msg = next_of_type(ws, "message")
                assert (msg["username"], msg["content"]) == (name_a, "hello from a")
            assert {name_a, name_b} <= set(next_of_type(wb, "presence")["users"])
            wb.send_json({"content": "   "})
            assert next_of_type(wb, "error")
        history = b.get("/api/messages").json()
        assert history[-1]["content"] == "hello from a"
        assert b.get(f"/api/messages?after={history[-1]['id']}").json() == []


def test_websocket_needs_login_and_good_origin(client):
    c = client
    if True:
        for headers in (ORIGIN, {}):
            try:
                with c.websocket_connect("/api/ws", headers=headers):
                    assert False, "should be rejected"
            except Exception:
                pass
        new_user(c)
        try:
            with c.websocket_connect("/api/ws", headers={**headers(c), "origin": "https://evil.example"}):
                assert False, "should be rejected"
        except Exception:
            pass
