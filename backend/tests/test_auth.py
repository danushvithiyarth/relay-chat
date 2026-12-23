"""Needs a running, migrated database (see README)."""
import uuid



def test_register_login_logout(client):
    user = {"username": f"t_{uuid.uuid4().hex[:8]}", "password": "test-pass-123"}
    c = client
    if True:
        assert c.get("/ready").status_code == 200
        assert c.post("/api/register", json=user).status_code == 201
        assert c.post("/api/register", json=user).status_code == 409
        assert c.post("/api/login", json={**user, "password": "wrong"}).status_code == 401
        assert c.post("/api/login", json=user).status_code == 200
        assert c.get("/api/me").json() == {"username": user["username"]}
        token = c.cookies["session"]
        assert c.post("/api/logout").status_code == 204
        c.cookies.set("session", token)
        assert c.get("/api/me").status_code == 401
