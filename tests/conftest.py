"""All tests are synthetic: forbid accidental network access or local credentials."""
import socket

import pytest


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("RAG_BACKEND", "markdown")

    def forbidden(*args, **kwargs):
        raise AssertionError("Offline tests must not open network connections")
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
