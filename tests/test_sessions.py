"""File-backed anonymous sessions, ownership and explicit schema migration."""

import secrets
import subprocess
import sys
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256

import pytest
from pydantic import ValidationError
from sqlalchemy import event, inspect, select
from sqlalchemy.exc import IntegrityError

from tasteloop.catalog_schema import (
    SchemaMismatch,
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
from tasteloop.sessions import Preferences, SessionStore, SessionUnavailable

NOW = datetime(2026, 11, 5, 12, 0, 0, 123456, tzinfo=UTC)


@pytest.fixture
def setup(tmp_path):
    database = Database(DatabaseConfig(tmp_path / "sessions.sqlite3"))
    database.initialize_storage()
    initialize_schema(database)
    catalog = generate_catalog()
    snapshot = CatalogStore(database).import_catalog(catalog)
    clock = [NOW]
    store = SessionStore(database, clock=lambda: clock[0])
    yield database, catalog, snapshot, store, clock
    database.close()


def preferences(profile):
    return Preferences.model_validate(profile.model_dump(exclude={"version", "derived_weights"}))


def test_secure_creation_stores_only_hash_and_copies_persona(setup, monkeypatch):
    database, catalog, snapshot, store, _ = setup
    calls = []
    original = secrets.token_urlsafe

    def token_urlsafe(nbytes):
        calls.append(nbytes)
        return original(nbytes)

    monkeypatch.setattr(secrets, "token_urlsafe", token_urlsafe)
    a = store.create(snapshot, "persona-01")
    b = store.create(snapshot, "persona-01")
    assert calls == [32, 32]
    assert a.token != b.token
    assert a.session.id != b.session.id
    assert len(a.token) == 43
    assert a.token not in repr(a)
    assert a.session.created_at == NOW  # Never the synthetic catalog timestamp.
    assert a.session.created_at != catalog.reference_at
    assert a.session.expires_at == NOW + timedelta(hours=24)
    profile = store.read_profile(a.token)
    assert preferences(profile).model_dump() == catalog.personas[0].model_dump(
        exclude={"id", "name"}
    )
    assert profile.version == 1
    assert profile.derived_weights == {}
    assert store.authenticate(a.token) == a.session
    with database.engine.connect() as connection:
        rows = connection.execute(sessions.select()).mappings().all()
        assert {r["token_hash"] for r in rows} == {
            sha256(a.token.encode()).hexdigest(),
            sha256(b.token.encode()).hexdigest(),
        }
        dump = "\n".join(connection.connection.driver_connection.iterdump())
        assert a.token not in dump and b.token not in dump
    assert CatalogStore(database).load(snapshot) == catalog


def test_session_and_profile_survive_reopen(setup):
    database, _, snapshot, store, clock = setup
    created = store.create(snapshot, "persona-02")
    original = store.read_profile(created.token)
    database.close()
    reopened = Database(database.config)
    try:
        new_store = SessionStore(reopened, clock=lambda: clock[0])
        assert new_store.authenticate(created.token) == created.session
        assert new_store.read_profile(created.token) == original
    finally:
        reopened.close()


def test_absolute_expiry_no_renewal_and_all_operations_reject_expired(setup):
    database, _, snapshot, store, clock = setup
    created = store.create(snapshot, "persona-01")
    original = store.read_profile(created.token)
    clock[0] = created.session.expires_at - timedelta(microseconds=1)
    assert store.authenticate(created.token).expires_at == NOW + timedelta(hours=24)
    store.replace_preferences(created.token, preferences(original))
    assert store.authenticate(created.token).expires_at == created.session.expires_at
    for instant in (created.session.expires_at, created.session.expires_at + timedelta(hours=1)):
        clock[0] = instant
        for action in (
            lambda: store.authenticate(created.token),
            lambda: store.read_profile(created.token),
            lambda: store.replace_preferences(created.token, preferences(original)),
            lambda: store.delete(created.token),
        ):
            with pytest.raises(SessionUnavailable, match="^session unavailable$"):
                action()
    with database.engine.connect() as connection:
        assert len(connection.execute(sessions.select()).all()) == 1
        assert connection.execute(select(profiles.c.version)).scalar_one() == 2


@pytest.mark.parametrize(
    "invalid", [None, True, 123, "", "x" * 42, "x" * 44, "' OR 1=1 --", "á" * 43, "A" * 43]
)
def test_invalid_tokens_never_create_or_access_data(setup, invalid):
    database, _, snapshot, store, _ = setup
    created = store.create(snapshot, "persona-01")
    profile = store.read_profile(created.token)
    for action in (
        lambda: store.authenticate(invalid),
        lambda: store.read_profile(invalid),
        lambda: store.replace_preferences(invalid, preferences(profile)),
        lambda: store.delete(invalid),
    ):
        with pytest.raises(SessionUnavailable, match="^session unavailable$"):
            action()
    assert store.read_profile(created.token) == profile
    with database.engine.connect() as connection:
        assert len(connection.execute(sessions.select()).all()) == 1


def test_session_ids_hashes_and_other_target_arguments_cannot_authorize(setup):
    _, _, snapshot, store, _ = setup
    a = store.create(snapshot, "persona-01")
    b = store.create(snapshot, "persona-01")
    before_b = store.read_profile(b.token)
    for invalid in (
        b.session.id,
        sha256(b.token.encode()).hexdigest(),
        a.token[:-1] + ("A" if a.token[-1] != "A" else "B"),
    ):
        with pytest.raises(SessionUnavailable):
            store.read_profile(invalid)
    with pytest.raises(TypeError):
        store.read_profile(a.token, session_id=b.session.id)
    with pytest.raises(TypeError):
        store.replace_preferences(a.token, preferences(before_b), session_id=b.session.id)
    assert store.read_profile(b.token) == before_b


def test_updates_and_deletion_are_scoped_and_do_not_mutate_catalog(setup):
    database, catalog, snapshot, store, _ = setup
    a = store.create(snapshot, "persona-01")
    b = store.create(snapshot, "persona-01")
    before_b = store.read_profile(b.token)
    changed = preferences(before_b).model_copy(
        update={
            "max_total_cents": 4001,
            "preferred_categories": ("italiana",),
        }
    )
    store.replace_preferences(a.token, changed)
    assert store.read_profile(a.token).max_total_cents == 4001
    assert store.read_profile(a.token).version == 2
    assert store.read_profile(b.token) == before_b
    # Returned mutable derived dictionary is not shared with persistence or B.
    returned = store.read_profile(a.token)
    returned.derived_weights["invented"] = 1.0
    assert store.read_profile(a.token).derived_weights == {}
    assert store.read_profile(b.token).derived_weights == {}
    store.delete(a.token)
    with pytest.raises(SessionUnavailable):
        store.authenticate(a.token)
    assert store.read_profile(b.token) == before_b
    with database.engine.connect() as connection:
        assert connection.execute(select(profiles.c.session_id)).scalars().all() == [b.session.id]
        assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    assert CatalogStore(database).load(snapshot) == catalog


def test_creation_failures_are_atomic_and_unknown_persona_is_not_copied(setup):
    database, _, snapshot, store, _ = setup
    with pytest.raises(ValueError, match="unknown catalog persona"):
        store.create(snapshot, "missing")
    with pytest.raises(KeyError):
        store.create("missing", "persona-01")

    def fail(_conn, _cursor, statement, _params, _ctx, _many):
        if statement.startswith("INSERT INTO preference_profiles"):
            raise RuntimeError("profile failure")

    event.listen(database.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="profile failure"):
            store.create(snapshot, "persona-01")
    finally:
        event.remove(database.engine, "before_cursor_execute", fail)
    with database.engine.connect() as connection:
        assert connection.execute(sessions.select()).all() == []
        assert connection.execute(profiles.select()).all() == []


def test_token_collision_never_overwrites_existing_session(setup, monkeypatch):
    _, _, snapshot, store, _ = setup
    created = store.create(snapshot, "persona-01")
    original = store.read_profile(created.token)
    monkeypatch.setattr(secrets, "token_urlsafe", lambda _size: created.token)
    with pytest.raises(IntegrityError):
        store.create(snapshot, "persona-02")
    assert store.read_profile(created.token) == original


def test_default_clock_is_real_utc_and_backwards_clock_does_not_authorize(setup):
    database, _, snapshot, _, _ = setup
    real_store = SessionStore(database)
    before = datetime.now(UTC)
    created = real_store.create(snapshot, "persona-01")
    after = datetime.now(UTC)
    assert before <= created.session.created_at <= after
    assert created.session.created_at.utcoffset() == timedelta(0)
    past_store = SessionStore(
        database, clock=lambda: created.session.created_at - timedelta(seconds=1)
    )
    with pytest.raises(SessionUnavailable):
        past_store.read_profile(created.token)


def test_session_profiles_are_copied_from_the_selected_snapshot(setup):
    database, _, snapshot, store, _ = setup
    other_catalog = generate_catalog(seed=43)
    persona = other_catalog.personas[0].model_copy(update={"max_total_cents": 4001})
    other_catalog = other_catalog.model_copy(
        update={"personas": (persona, *other_catalog.personas[1:])}
    )
    other = CatalogStore(database).import_catalog(other_catalog)
    a = store.create(snapshot, "persona-01")
    b = store.create(other, "persona-01")
    assert store.read_profile(a.token).max_total_cents == 3000
    assert store.read_profile(b.token).max_total_cents == 4001
    store.delete(a.token)
    assert store.read_profile(b.token).max_total_cents == 4001


def test_invalid_profile_updates_leave_own_and_other_data_unchanged(setup):
    _, _, snapshot, store, _ = setup
    a = store.create(snapshot, "persona-01")
    b = store.create(snapshot, "persona-01")
    before = store.read_profile(a.token)
    for value in (-1, 2**63, True, "4000", 1.0):
        with pytest.raises((ValidationError, TypeError, ValueError)):
            store.replace_preferences(
                a.token, preferences(before).model_copy(update={"max_total_cents": value})
            )
    with pytest.raises(ValueError, match="area does not belong"):
        store.replace_preferences(
            a.token, preferences(before).model_copy(update={"area_id": "missing"})
        )
    assert store.read_profile(a.token) == before
    assert store.read_profile(b.token) == before


def test_profile_foreign_keys_bind_snapshot_and_owner(setup):
    database, _, snapshot, store, _ = setup
    other = CatalogStore(database).import_catalog(generate_catalog(seed=43))
    created = store.create(snapshot, "persona-01")
    for changes in ({"snapshot_id": other}, {"session_id": "missing"}, {"area_id": "missing"}):
        with pytest.raises(IntegrityError, match="FOREIGN KEY"):
            with database.engine.begin() as connection:
                connection.execute(profiles.update().values(**changes))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        with database.engine.begin() as connection:
            connection.execute(sessions.update().values(persona_id="missing"))
    assert store.authenticate(created.token).snapshot_id == snapshot


@pytest.mark.parametrize(
    "instant",
    [
        datetime(2026, 11, 5),
        datetime(2026, 11, 5, tzinfo=timezone(timedelta(hours=-3))),
        "now",
        datetime.max.replace(tzinfo=UTC),
    ],
)
def test_bad_clock_cannot_create_partial_session(setup, instant):
    database, _, snapshot, store, clock = setup
    clock[0] = instant
    with pytest.raises((ValueError, TypeError)):
        store.create(snapshot, "persona-01")
    with database.engine.connect() as connection:
        assert connection.execute(sessions.select()).all() == []


def make_v1(database):
    # Catalog DDL is unchanged from v1. Remove the empty later tables.
    from tasteloop.catalog_schema import V3_ADDITIONS

    with database.engine.begin() as connection:
        for table in reversed(V3_ADDITIONS):
            table.drop(connection)
        profiles.drop(connection)
        sessions.drop(connection)
        connection.execute(schema_version.update().values(version=1))


def test_explicit_migration_preserves_existing_snapshots(setup):
    database, catalog, snapshot, _, clock = setup
    other_catalog = generate_catalog(seed=43)
    other_snapshot = CatalogStore(database).import_catalog(other_catalog)
    make_v1(database)
    with pytest.raises(SchemaMismatch):
        initialize_schema(database)  # Initialization must not migrate implicitly.
    with pytest.raises(SchemaMismatch):
        CatalogStore(database).load(snapshot)
    migrate_schema(database)
    assert CatalogStore(database).load(snapshot).model_dump_json() == catalog.model_dump_json()
    assert CatalogStore(database).load(other_snapshot) == other_catalog
    store = SessionStore(database, clock=lambda: clock[0])
    a = store.create(snapshot, "persona-01")
    clock[0] += timedelta(hours=1)
    b = store.create(other_snapshot, "persona-02")
    initial_a = store.read_profile(a.token)
    before_b = store.read_profile(b.token)
    store.replace_preferences(
        a.token,
        preferences(initial_a).model_copy(
            update={
                "max_total_cents": 4001,
                "preferred_categories": ("mexicana",),
            }
        ),
    )
    before_a = store.read_profile(a.token)
    assert before_a.version == 2
    assert before_a.max_total_cents == 4001
    assert before_a.preferred_categories == ("mexicana",)
    assert before_b.version == 1
    assert a.session.id != b.session.id
    assert a.session.expires_at != b.session.expires_at

    migrate_schema(database)  # Reexecution must preserve existing private data.

    assert store.authenticate(a.token) == a.session
    assert store.authenticate(b.token) == b.session
    assert store.read_profile(a.token) == before_a
    assert store.read_profile(b.token) == before_b
    assert CatalogStore(database).load(snapshot).model_dump_json() == catalog.model_dump_json()
    assert (
        CatalogStore(database).load(other_snapshot).model_dump_json()
        == other_catalog.model_dump_json()
    )
    with database.engine.connect() as connection:
        require_schema(connection)
        assert connection.execute(select(schema_version.c.version)).scalar_one() == 3
        assert set(connection.execute(select(sessions.c.id)).scalars()) == {
            a.session.id,
            b.session.id,
        }
        assert set(connection.execute(select(profiles.c.session_id)).scalars()) == {
            a.session.id,
            b.session.id,
        }


def test_migration_failure_restores_v1_without_partial_tables(setup):
    database, catalog, snapshot, _, _ = setup
    make_v1(database)

    def fail(_conn, _cursor, statement, _params, _ctx, _many):
        if statement.lstrip().startswith("CREATE TABLE preference_profiles"):
            raise RuntimeError("migration failure")

    event.listen(database.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="migration failure"):
            migrate_schema(database)
    finally:
        event.remove(database.engine, "before_cursor_execute", fail)
    with database.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == 1
        assert "demo_sessions" not in inspect(connection).get_table_names()
        assert "preference_profiles" not in inspect(connection).get_table_names()
    migrate_schema(database)
    assert CatalogStore(database).load(snapshot) == catalog


def test_migration_cli_is_explicit_and_preserves_catalog(setup, monkeypatch):
    database, catalog, snapshot, _, _ = setup
    make_v1(database)
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(database.config.path))
    subprocess.run(
        [sys.executable, "-m", "tasteloop.catalog_store", "migrate"],
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert CatalogStore(database).load(snapshot) == catalog


def test_migration_refuses_unknown_version_without_changing_data(setup):
    database, _, snapshot, store, _ = setup
    created = store.create(snapshot, "persona-01")
    with database.engine.begin() as connection:
        connection.execute(schema_version.update().values(version=999))
    with pytest.raises(SchemaMismatch):
        migrate_schema(database)
    with pytest.raises(SchemaMismatch):
        store.authenticate(created.token)
    with database.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == 999
        assert connection.execute(select(sessions.c.id)).scalars().all() == [created.session.id]
        assert connection.execute(select(profiles.c.session_id)).scalars().all() == [
            created.session.id
        ]


def test_importing_session_module_does_not_create_storage(tmp_path, monkeypatch):
    destination = tmp_path / "not-created" / "sessions.sqlite3"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(destination))
    subprocess.run(
        [sys.executable, "-B", "-c", "import tasteloop.sessions"],
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert not destination.parent.exists()
