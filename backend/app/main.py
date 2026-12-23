"""Application entry point."""
import asyncio
import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from prometheus_client import make_asgi_app

from . import pubsub
from .auth import router
from .chat import on_notification, router as chat_router
from .db import pool


@asynccontextmanager
async def lifespan(app: FastAPI):
    pool.open()
    listener = asyncio.create_task(pubsub.run_subscriber(on_notification))
    yield
    listener.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await listener
    pool.close()


app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.include_router(chat_router)
app.mount("/metrics", make_asgi_app())


@app.get("/health")
def health():
    """Is the process alive? Use for the liveness probe."""
    return {"status": "ok"}


@app.get("/ready")
def ready():
    """Can it reach the database? Use for the readiness probe."""
    try:
        with pool.connection(timeout=2) as conn:
            conn.execute("SELECT 1")
    except Exception:
        raise HTTPException(503, "Database unavailable")
    return {"status": "ready"}
