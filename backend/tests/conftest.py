import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session", autouse=True)
def running_app():
    """Start the app once (database pool and message listener) for all tests."""
    with TestClient(app):
        yield


@pytest.fixture
def client():
    """A fresh browser with its own cookies, talking to the already running app."""
    return TestClient(app, base_url="https://testserver")
