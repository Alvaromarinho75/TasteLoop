"""Offline smoke check of the installed package and ASGI lifecycle."""

import socket

from fastapi.testclient import TestClient

from tasteloop.main import create_app


def test_app_starts_and_serves_health_without_external_network_or_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def guard_connect(original):
        def connect(sock, address):
            # Windows asyncio uses loopback sockets internally for socketpair().
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                assert address[0] in {"127.0.0.1", "::1"}, "External network is forbidden"
            return original(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guard_connect(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard_connect(socket.socket.connect_ex))

    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok"}
