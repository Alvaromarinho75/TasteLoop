"""Cross-layer recovery: migrate, serve, reopen with another default snapshot."""

import socket
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tasteloop.catalog_schema import (
    V3_ADDITIONS,
    initialize_schema,
    migrate_schema,
    profiles,
    require_schema,
    schema_version,
    sessions,
)
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.main import create_app
from tasteloop.pricing import fits_budget, is_quote_current, total_cents
from tasteloop.sessions import Preferences, SessionStore


def test_migrated_catalog_and_private_state_survive_http_restart(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def guard(original):
        def connect(sock, address):
            if sock.family in (socket.AF_INET, socket.AF_INET6):
                assert address[0] in {"127.0.0.1", "::1"}, "External network forbidden"
            return original(sock, address)

        return connect

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))
    config = DatabaseConfig(tmp_path / "integrated.sqlite3")
    db = Database(config)
    db.initialize_storage()
    initialize_schema(db)
    first = generate_catalog()
    second = generate_catalog(seed=43)
    second = second.model_copy(
        update={
            "personas": (
                second.personas[0].model_copy(update={"max_total_cents": 4001}),
                *second.personas[1:],
            )
        }
    )
    first_id = CatalogStore(db).import_catalog(first)
    second_id = CatalogStore(db).import_catalog(second)
    # The unchanged catalog tables form the v1 fixture used by migration tests.
    # Historical v1 DDL is also checked independently in the T6 audit probe.
    with db.engine.begin() as connection:
        for table in reversed(V3_ADDITIONS):
            table.drop(connection)
        profiles.drop(connection)
        sessions.drop(connection)
        connection.execute(schema_version.update().values(version=1))
    migrate_schema(db)
    db.close()

    origin = "http://localhost"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(config.path))
    monkeypatch.setenv("TASTELOOP_ORIGIN", origin)
    monkeypatch.setenv("TASTELOOP_CATALOG_SNAPSHOT", first_id)
    monkeypatch.setenv("TASTELOOP_CSRF_SECRET", bytes(range(32)).hex())
    monkeypatch.setenv("TASTELOOP_ALLOW_INSECURE_LOCALHOST", "true")
    # CookieJar checks Expires against wall time; freeze the service at today's
    # instant so this test does not start discarding cookies after a fixed date.
    clock = [datetime.now(UTC)]
    with TestClient(create_app(clock=lambda: clock[0]), base_url=origin) as a:
        created_a = a.post(
            "/api/session", headers={"Origin": origin}, json={"persona_id": "persona-01"}
        )
        assert created_a.status_code == 201
        token_a = a.cookies.get("tasteloop_session_dev")
        csrf_a = created_a.json()["csrf_token"]
        expires_a = created_a.json()["expires_at"]

    # A deployment restart selects B for new sessions; A must keep its own snapshot.
    monkeypatch.setenv("TASTELOOP_CATALOG_SNAPSHOT", second_id)
    clock[0] += timedelta(hours=1)
    with TestClient(create_app(clock=lambda: clock[0]), base_url=origin) as b:
        created_b = b.post(
            "/api/session", headers={"Origin": origin}, json={"persona_id": "persona-01"}
        )
        assert created_b.status_code == 201
        before_b = created_b.json()
        token_b = b.cookies.get("tasteloop_session_dev")
        db = Database(config)
        try:
            store = SessionStore(db, clock=lambda: clock[0])
            assert store.authenticate(token_a).snapshot_id == first_id
            assert store.authenticate(token_b).snapshot_id == second_id
            profile_a = store.read_profile(token_a)
            assert profile_a.max_total_cents == 3000
            changed = Preferences.model_validate(
                profile_a.model_dump(exclude={"version", "derived_weights"})
            ).model_copy(update={"max_total_cents": 4000, "area_id": "demo-north"})
            store.replace_preferences(token_a, changed)
            migrate_schema(db)  # Must preserve populated private tables too.
            assert b.get("/api/session").json() == before_b
            recovered = CatalogStore(db).load(first_id)
            assert recovered.model_dump_json() == first.model_dump_json()
            assert CatalogStore(db).load(second_id).model_dump_json() == second.model_dump_json()
            for offer_id, expected in (("offer-001", 4000), ("offer-002", 4001)):
                offer = next(o for o in recovered.offers if o.id == offer_id)
                quote = next(
                    q
                    for q in recovered.quotes
                    if q.offer_id == offer_id and q.area_id == changed.area_id
                )
                total = total_cents(offer.price_cents, quote.fee_cents)
                assert total == expected
                assert fits_budget(total, changed.max_total_cents) is (expected == 4000)
                assert is_quote_current(quote, at=recovered.reference_at)
                assert not is_quote_current(quote, at=quote.valid_until)
            with db.engine.connect() as connection:
                require_schema(connection)
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
                assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
        finally:
            db.close()

    # New engine/lifespan and persistent HMAC key recover both private identities.
    with TestClient(create_app(clock=lambda: clock[0]), base_url=origin) as a:
        a.cookies.set("tasteloop_session_dev", token_a)
        current_a = a.get("/api/session")
        assert current_a.status_code == 200
        assert current_a.json()["expires_at"] == expires_a
        assert current_a.json()["csrf_token"] == csrf_a
        assert current_a.json()["profile"]["version"] == 2
        assert current_a.json()["profile"]["max_total_cents"] == 4000
        assert "set-cookie" not in current_a.headers
        assert current_a.headers["cache-control"] == "no-store"
        wrong_csrf = {"Origin": origin, "X-CSRF-Token": before_b["csrf_token"]}
        assert a.delete("/api/session", headers=wrong_csrf).status_code == 403
        own_csrf = {"Origin": origin, "X-CSRF-Token": csrf_a}
        assert a.post("/api/session", headers=own_csrf, json={}).status_code == 409
        assert a.get("/api/session").json() == current_a.json()
        assert a.delete("/api/session", headers=own_csrf).status_code == 204
        a.cookies.set("tasteloop_session_dev", token_a)
        assert a.get("/api/session").status_code == 401
        a.cookies.clear()
        a.cookies.set("tasteloop_session_dev", token_b)
        assert a.get("/api/session").json() == before_b
        clock[0] = datetime.fromisoformat(before_b["expires_at"])
        assert a.get("/api/session").status_code == 401

    db = Database(config)
    try:
        assert CatalogStore(db).load(first_id).model_dump_json() == first.model_dump_json()
        assert CatalogStore(db).load(second_id).model_dump_json() == second.model_dump_json()
        with db.engine.connect() as connection:
            # A was deleted with its profile; expired B is retained but unauthorized.
            assert len(connection.execute(sessions.select()).all()) == 1
            assert len(connection.execute(profiles.select()).all()) == 1
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        db.close()
