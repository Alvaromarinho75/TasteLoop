"""HTTP requests through ASGI TestClient, real SQLite and isolated cookie jars."""

import json
import socket
from contextlib import ExitStack
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from tasteloop.catalog_schema import initialize_schema, profiles, sessions
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.http_security import HttpSettings
from tasteloop.main import create_app
from tasteloop.sessions import SessionStore


@pytest.fixture(autouse=True)
def offline_network(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def guard(original):
        def connect(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                assert address[0] in {"127.0.0.1", "::1"}, "External network forbidden"
            return original(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))


@pytest.fixture
def provisioned(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "http.sqlite3"))
    db.initialize_storage()
    initialize_schema(db)
    snapshot = CatalogStore(db).import_catalog(generate_catalog())
    clock = [datetime.now(UTC)]
    configured = HttpSettings("https://testserver", snapshot, bytes(range(32)))
    yield db, configured, clock
    db.close()


@pytest.fixture
def api(provisioned):
    db, settings, clock = provisioned
    app = create_app(settings=settings, database_config=db.config, clock=lambda: clock[0])
    with ExitStack() as stack:
        client = stack.enter_context(TestClient(app, base_url=settings.origin))

        def visitor():
            # The application lifespan is already active; only use a separate cookie jar.
            other = TestClient(app, base_url=settings.origin)
            stack.callback(other.close)
            return other

        yield SimpleNamespace(
            db=db, settings=settings, clock=clock, app=app, client=client, visitor=visitor
        )


def create(client, origin="https://testserver", persona="persona-01"):
    return client.post("/api/session", headers={"Origin": origin}, json={"persona_id": persona})


def csrf_headers(response, origin="https://testserver"):
    return {"Origin": origin, "X-CSRF-Token": response.json()["csrf_token"]}


def assert_private(response):
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert "access-control-allow-origin" not in response.headers


def test_full_lifecycle_cookie_flags_and_no_body_credentials(api):
    created = create(api.client)
    assert created.status_code == 201
    assert set(created.json()) == {"expires_at", "profile", "csrf_token"}
    cookie = created.headers["set-cookie"]
    assert cookie.startswith("__Host-tasteloop_session=")
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=86400", "expires="):
        assert flag in cookie
    assert "Domain=" not in cookie
    token = api.client.cookies.get(api.settings.cookie_name)
    assert token not in created.text
    assert_private(created)
    current = api.client.get("/api/session")
    assert current.status_code == 200
    assert current.json() == created.json()
    assert "set-cookie" not in current.headers
    with api.db.engine.connect() as connection:
        digest = connection.execute(select(sessions.c.token_hash)).scalar_one()
    assert digest not in current.text
    assert_private(current)
    ended = api.client.delete("/api/session", headers=csrf_headers(current))
    assert ended.status_code == 204 and ended.content == b""
    assert "Max-Age=0" in ended.headers["set-cookie"]
    assert "HttpOnly" in ended.headers["set-cookie"]
    assert "Secure" in ended.headers["set-cookie"]
    assert_private(ended)
    assert api.client.cookies.get(api.settings.cookie_name) is None
    assert api.client.get("/api/session").status_code == 401
    api.client.cookies.set(api.settings.cookie_name, token)
    assert api.client.get("/api/session").status_code == 401
    with api.db.engine.connect() as connection:
        assert connection.execute(sessions.select()).all() == []
        assert connection.execute(profiles.select()).all() == []


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "https://evil.test",
        "https://testserver/",
        "https://testserver:443",
        "http://testserver",
    ],
)
def test_mutable_origin_is_exact_and_checked_before_other_inputs(api, origin):
    headers = {"Origin": origin} if origin is not None else {}
    headers.update({"Referer": "https://testserver/", "X-Forwarded-Host": "testserver"})
    response = api.client.post("/api/session", headers=headers, content="broken json")
    assert response.status_code == 403
    assert_private(response)
    assert "set-cookie" not in response.headers
    with api.db.engine.connect() as connection:
        assert connection.execute(sessions.select()).all() == []


def test_duplicate_origin_and_csrf_headers_are_rejected(api):
    response = api.client.post(
        "/api/session",
        headers=[("Origin", api.settings.origin)] * 2,
        json={"persona_id": "persona-01"},
    )
    assert response.status_code == 403
    created = create(api.client)
    response = api.client.delete(
        "/api/session",
        headers=[
            ("Origin", api.settings.origin),
            ("X-CSRF-Token", created.json()["csrf_token"]),
            ("X-CSRF-Token", created.json()["csrf_token"]),
        ],
    )
    assert response.status_code == 403
    assert api.client.get("/api/session").status_code == 200


def test_get_allows_missing_origin_but_rejects_foreign_origin(api):
    create(api.client)
    assert api.client.get("/api/session").status_code == 200
    assert (
        api.client.get("/api/session", headers={"Origin": api.settings.origin}).status_code == 200
    )
    for value in ("null", "https://evil.test"):
        response = api.client.get("/api/session", headers={"Origin": value})
        assert response.status_code == 403
        assert "profile" not in response.json()
        assert_private(response)


@pytest.mark.parametrize("csrf", [None, "wrong", "0" * 64])
def test_existing_session_requires_csrf_for_post_and_delete(api, csrf):
    created = create(api.client)
    token = api.client.cookies.get(api.settings.cookie_name)
    headers = {"Origin": api.settings.origin}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    for method in ("post", "delete"):
        response = getattr(api.client, method)("/api/session", headers=headers)
        assert response.status_code == 403
        assert "set-cookie" not in response.headers
        assert_private(response)
    assert api.client.get("/api/session").json() == created.json()
    assert api.client.cookies.get(api.settings.cookie_name) == token


def test_existing_session_conflicts_without_replacement_or_renewal(api):
    created = create(api.client)
    token = api.client.cookies.get(api.settings.cookie_name)
    api.clock[0] += timedelta(hours=1)
    response = api.client.post(
        "/api/session", headers=csrf_headers(created), json={"persona_id": "persona-02"}
    )
    assert response.status_code == 409
    assert "set-cookie" not in response.headers
    assert api.client.cookies.get(api.settings.cookie_name) == token
    assert api.client.get("/api/session").json() == created.json()


def test_two_visitors_cannot_select_or_end_another_session(api):
    other = api.visitor()
    a = create(api.client, persona="persona-01")
    b = create(other, persona="persona-02")
    assert a.json()["profile"] != b.json()["profile"]
    assert a.json()["csrf_token"] != b.json()["csrf_token"]
    stolen_csrf = api.client.delete("/api/session", headers=csrf_headers(b))
    assert stolen_csrf.status_code == 403
    victim_token = other.cookies.get(api.settings.cookie_name)
    victim_id = SessionStore(api.db, clock=lambda: api.clock[0]).authenticate(victim_token).id
    for query in ("session_id=" + victim_id, "user_id=" + victim_id, "token=" + victim_id):
        response = api.client.get("/api/session?" + query)
        assert response.status_code == 422
        assert "profile" not in response.json()
    response = api.client.get(
        "/api/session",
        headers={
            "X-Session-ID": victim_id,
            "Authorization": "Bearer " + victim_token,
        },
    )
    assert response.json() == a.json()  # Header never chooses identity.
    anonymous = api.visitor()
    assert (
        anonymous.get(
            "/api/session",
            headers={
                "Authorization": "Bearer " + victim_token,
            },
        ).status_code
        == 401
    )
    assert (
        api.client.put(
            "/api/session", headers=csrf_headers(a), json={"session_id": victim_id}
        ).status_code
        == 405
    )
    assert api.client.get("/api/session/" + victim_id).status_code == 404
    assert api.client.delete("/api/session", headers=csrf_headers(a)).status_code == 204
    assert other.get("/api/session").json() == b.json()


@pytest.mark.parametrize("value", ["", "bad", "A" * 43, "a" * 64])
def test_invalid_cookie_is_401_and_never_bootstraps(api, value):
    api.client.cookies.set(api.settings.cookie_name, value)
    for method in ("get", "post", "delete"):
        response = getattr(api.client, method)(
            "/api/session", headers={"Origin": api.settings.origin}
        )
        assert response.status_code == 401
        assert "set-cookie" not in response.headers
        assert_private(response)


def test_adulterated_and_duplicate_cookies_are_rejected(api):
    create(api.client)
    token = api.client.cookies.get(api.settings.cookie_name)
    bad = token[:-1] + ("A" if token[-1] != "A" else "B")
    for cookie in (
        f"{api.settings.cookie_name}={bad}",
        f"{api.settings.cookie_name}={token}; {api.settings.cookie_name}={token}",
    ):
        response = api.client.get("/api/session", headers={"Cookie": cookie})
        assert response.status_code == 401


def test_expiry_boundary_is_401_for_every_operation_without_renewal(api):
    created = create(api.client)
    expiry = datetime.fromisoformat(created.json()["expires_at"])
    api.clock[0] = expiry - timedelta(microseconds=1)
    assert api.client.get("/api/session").json() == created.json()
    api.clock[0] = expiry
    for method in ("get", "post", "delete"):
        response = getattr(api.client, method)("/api/session", headers=csrf_headers(created))
        assert response.status_code == 401
        assert "profile" not in response.json()
        assert_private(response)


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"persona_id": "missing"},
        {"persona_id": "persona-01", "session_id": "victim"},
        {"persona_id": True},
    ],
)
def test_invalid_bootstrap_body_does_not_allocate_session(api, body):
    response = api.client.post("/api/session", headers={"Origin": api.settings.origin}, json=body)
    assert response.status_code == 422
    assert response.json() in (
        {"detail": "Invalid session request"},
        {"detail": "Unknown catalog persona"},
    )
    with api.db.engine.connect() as connection:
        assert connection.execute(sessions.select()).all() == []


@pytest.mark.parametrize("size,expected_status", [(4096, 201), (4097, 413)])
def test_bootstrap_body_byte_boundaries(api, size, expected_status):
    base = b'{"persona_id":"persona-01"}'
    body = base + b" " * (size - len(base))
    assert isinstance(body, bytes)
    assert len(body) == size
    assert json.loads(body.decode("utf-8")) == {"persona_id": "persona-01"}
    assert api.client.cookies.get(api.settings.cookie_name) is None
    response = api.client.post(
        "/api/session",
        headers={"Origin": api.settings.origin, "Content-Type": "application/json"},
        content=body,
    )
    assert response.status_code == expected_status
    assert_private(response)
    if expected_status == 201:
        assert api.client.cookies.get(api.settings.cookie_name) is not None
        assert api.client.get("/api/session").json() == response.json()
    else:
        assert "set-cookie" not in response.headers
        with api.db.engine.connect() as connection:
            assert connection.execute(sessions.select()).all() == []


def test_content_type_host_and_transport_guards(api):
    assert (
        api.client.post(
            "/api/session", headers={"Origin": api.settings.origin}, content="{}"
        ).status_code
        == 415
    )
    response = api.client.get("/api/session", headers={"Host": "evil.test"})
    assert response.status_code == 400
    response = api.client.get("http://testserver/api/session")
    assert response.status_code == 400
    assert "set-cookie" not in response.headers


def test_reopening_storage_preserves_cookie_profile_expiry_and_csrf(provisioned):
    db, settings, clock = provisioned
    with TestClient(
        create_app(settings=settings, database_config=db.config, clock=lambda: clock[0]),
        base_url=settings.origin,
    ) as first:
        created = create(first)
        token = first.cookies.get(settings.cookie_name)
    with TestClient(
        create_app(settings=settings, database_config=db.config, clock=lambda: clock[0]),
        base_url=settings.origin,
    ) as second:
        second.cookies.set(settings.cookie_name, token)
        response = second.get("/api/session")
        assert response.status_code == 200 and response.json() == created.json()
        assert second.delete("/api/session", headers=csrf_headers(response)).status_code == 204


def test_local_development_is_explicit(provisioned):
    db, settings, clock = provisioned
    local = replace(settings, origin="http://127.0.0.1:8000", allow_insecure_localhost=True)
    with TestClient(
        create_app(settings=local, database_config=db.config, clock=lambda: clock[0]),
        base_url=local.origin,
    ) as client:
        response = create(client, origin=local.origin)
        assert response.status_code == 201
        cookie = response.headers["set-cookie"]
        assert cookie.startswith("tasteloop_session_dev=")
        assert "Secure" not in cookie
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie


@pytest.mark.parametrize("error_type", [RuntimeError, ValueError])
def test_internal_errors_do_not_expose_credentials_or_log_parameters(
    api, monkeypatch, caplog, error_type
):
    secret = "private-request-parameter"

    def fail(*_args):
        raise error_type(secret)

    monkeypatch.setattr(api.app.state.store, "create", fail)
    response = create(api.client)
    assert response.status_code == 500
    assert secret not in response.text and secret not in caplog.text
    assert_private(response)


def test_http_rate_limits_are_applied(provisioned):
    db, settings, clock = provisioned
    configured = replace(settings, creations_per_minute=1, requests_per_minute=1)
    with TestClient(
        create_app(settings=configured, database_config=db.config, clock=lambda: clock[0]),
        base_url=settings.origin,
    ) as client:
        create(client)
        assert client.get("/api/session").status_code == 200
        assert client.get("/api/session").status_code == 429
        client.cookies.clear()
        response = create(client)
        assert response.status_code == 429
        assert response.headers["Retry-After"] == "60"


def test_startup_does_not_create_missing_storage(tmp_path, provisioned):
    _, settings, _ = provisioned
    config = DatabaseConfig(tmp_path / "must-not-exist" / "db.sqlite3")
    with pytest.raises(OperationalError, match="unable to open database file"):
        with TestClient(create_app(settings=settings, database_config=config)):
            pass
    assert not config.path.parent.exists()


def test_empty_authentication_and_sanitized_errors(api):
    for response in (
        api.client.get("/api/session"),
        api.client.delete("/api/session", headers={"Origin": api.settings.origin}),
    ):
        assert response.status_code == 401
        assert response.json() == {"detail": "Session unavailable"}
        assert_private(response)
    private_value = "input-that-must-not-be-echoed"
    response = api.client.post(
        "/api/session",
        headers={"Origin": api.settings.origin},
        json={"persona_id": "persona-01", "token": private_value},
    )
    assert response.status_code == 422
    assert private_value not in response.text
    assert_private(response)
    response = api.client.post(
        "/api/session",
        headers={"Origin": api.settings.origin, "Content-Type": "application/json"},
        content="{malformed",
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid session request"}


def test_csrf_key_change_is_explicit_and_does_not_renew_session(provisioned):
    db, settings, clock = provisioned
    with TestClient(
        create_app(settings=settings, database_config=db.config, clock=lambda: clock[0]),
        base_url=settings.origin,
    ) as first:
        original = create(first)
        token = first.cookies.get(settings.cookie_name)
    changed = replace(settings, csrf_secret=bytes(reversed(range(32))))
    with TestClient(
        create_app(settings=changed, database_config=db.config, clock=lambda: clock[0]),
        base_url=settings.origin,
    ) as second:
        second.cookies.set(settings.cookie_name, token)
        current = second.get("/api/session")
        assert current.json()["expires_at"] == original.json()["expires_at"]
        assert current.json()["profile"] == original.json()["profile"]
        assert current.json()["csrf_token"] != original.json()["csrf_token"]
        assert second.delete("/api/session", headers=csrf_headers(original)).status_code == 403
        assert second.delete("/api/session", headers=csrf_headers(current)).status_code == 204
