"""Register, login, logout and "who am I"."""
import hashlib
import os
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from prometheus_client import Counter
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .db import pool

router = APIRouter(prefix="/api")
hasher = PasswordHasher()
FAILED_LOGINS = Counter("chat_failed_logins_total", "Failed login attempts")
# Keep true in production (HTTPS). Set to false only for local HTTP.
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"
# Used so an unknown username takes as long as a wrong password.
DUMMY_HASH = hasher.hash("dummy-password")


class NewUser(BaseModel):
    username: str = Field(min_length=3, max_length=30, pattern=r"^[a-z0-9_]+$")
    password: str = Field(min_length=8, max_length=128)


class Login(BaseModel):
    username: str = Field(max_length=30)
    password: str = Field(max_length=128)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/register", status_code=201)
def register(user: NewUser):
    try:
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
                (user.username, hasher.hash(user.password)),
            )
    except UniqueViolation:
        raise HTTPException(409, "Username already taken")
    return {"username": user.username}


@router.post("/login")
def login(data: Login, response: Response):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = %s",
            (data.username,),
        ).fetchone()
    try:
        hasher.verify(row[1] if row else DUMMY_HASH, data.password)
        valid = row is not None
    except VerifyMismatchError:
        valid = False
    if not valid:
        FAILED_LOGINS.inc()
        raise HTTPException(401, "Wrong username or password")

    token = secrets.token_urlsafe(32)
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO sessions VALUES (%s, %s, now() + interval '1 day')",
            (token_hash(token), row[0]),
        )
    response.set_cookie("session", token, max_age=86400, httponly=True,
                        secure=COOKIE_SECURE, samesite="lax")
    return {"username": data.username}


def user_from_session(session: str | None) -> dict | None:
    if not session:
        return None
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT u.id, u.username FROM sessions s "
            "JOIN users u ON u.id = s.user_id "
            "WHERE s.token_hash = %s AND s.expires_at > now()",
            (token_hash(session),),
        ).fetchone()
    return {"id": row[0], "username": row[1]} if row else None


def current_user(session: str | None = Cookie(None)) -> dict:
    user = user_from_session(session)
    if not user:
        raise HTTPException(401, "Not logged in")
    return user


@router.get("/me")
def me(user: dict = Depends(current_user)):
    return {"username": user["username"]}


@router.post("/logout", status_code=204)
def logout(response: Response, session: str | None = Cookie(None)):
    if session:
        with pool.connection() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = %s",
                         (token_hash(session),))
    response.delete_cookie("session")
