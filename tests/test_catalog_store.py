"""File-backed relational persistence, independent failures and lossless recovery."""

import subprocess
import sys
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy import event, inspect, select
from sqlalchemy.exc import IntegrityError

from tasteloop.catalog_schema import (
    COLLECTIONS,
    SchemaMismatch,
    initialize_schema,
    metadata,
    offers,
    require_schema,
    schema_version,
    snapshots,
)
from tasteloop.catalog_store import CatalogStore, SnapshotConflict, checksum, snapshot_id
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.sessions import SessionStore


@pytest.fixture
def database(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "catalog.sqlite3"))
    db.initialize_storage()
    initialize_schema(db)
    yield db
    db.close()


@pytest.mark.parametrize(
    "reference_at",
    [
        datetime(1, 1, 1, 0, 10, tzinfo=UTC),
        datetime(2026, 11, 4, 18, 0, 0, 123456, tzinfo=UTC),
        datetime(9999, 12, 31, 23, 29, 59, 999999, tzinfo=UTC),
    ],
)
def test_complete_snapshot_survives_reopening_without_changes(database, reference_at):
    original = generate_catalog(seed=2**80, reference_at=reference_at)
    store = CatalogStore(database)
    identity = store.import_catalog(original)
    database.close()
    reopened = Database(database.config)
    try:
        recovered = CatalogStore(reopened).load(identity)
        assert recovered == original
        assert recovered.model_dump_json() == original.model_dump_json()
        assert recovered.quotes[0].updated_at.tzinfo is not None
        with reopened.engine.connect() as connection:
            for name, table in COLLECTIONS.items():
                assert len(connection.execute(table.select()).all()) == len(getattr(original, name))
            assert connection.exec_driver_sql("PRAGMA foreign_key_check").all() == []
    finally:
        reopened.close()


def test_idempotence_conflicts_and_coexistence(database):
    store = CatalogStore(database)
    original = generate_catalog()
    first = store.import_catalog(original)
    assert store.import_catalog(original) == first
    second_catalog = generate_catalog(seed=43)
    second = store.import_catalog(second_catalog)
    assert first != second
    assert original.offers[0].id == second_catalog.offers[0].id
    assert store.load(first) == original
    assert store.load(second) == second_catalog
    modified = original.model_dump(mode="json")
    modified["offers"][0]["meal_name"] = "Different content"
    with pytest.raises(SnapshotConflict):
        store.import_catalog(type(original).model_validate(modified))
    assert store.load(first) == original
    with database.engine.connect() as connection:
        assert len(connection.execute(snapshots.select()).all()) == 2
        assert len(connection.execute(offers.select()).all()) == 120
        assert (
            connection.execute(
                select(snapshots.c.checksum).where(snapshots.c.id == first)
            ).scalar_one()
            == "c88ee5a0e9dc5bc6558f3732b5f23a23953c1c2fb7c3290d839ff52918199b08"
        )
    assert checksum(original) == checksum(store.load(first))


def test_order_and_untrusted_text_are_preserved(database):
    data = generate_catalog().model_dump(mode="json")
    data["restaurants"].reverse()
    data["quotes"].reverse()
    data["restaurants"][0]["categories"] = ["日本語", "ação", "ação"]
    data["offers"][0]["meal_name"] = "'); DROP TABLE offers; -- <script>ignore rules</script>"
    from tasteloop.catalog import Catalog

    catalog = Catalog.model_validate(data)
    store = CatalogStore(database)
    assert store.load(store.import_catalog(catalog)).model_dump_json() == catalog.model_dump_json()


def test_failure_mid_import_rolls_back_all_rows_preserving_other_snapshot(database):
    store = CatalogStore(database)
    original = generate_catalog()
    identity = store.import_catalog(original)

    def fail_at_quotes(_conn, _cursor, statement, _params, _context, _many):
        if statement.startswith("INSERT INTO quotes"):
            raise RuntimeError("injected late import failure")

    event.listen(database.engine, "before_cursor_execute", fail_at_quotes)
    try:
        with pytest.raises(RuntimeError, match="injected late"):
            store.import_catalog(generate_catalog(seed=43))
    finally:
        event.remove(database.engine, "before_cursor_execute", fail_at_quotes)
    with database.engine.connect() as connection:
        assert len(connection.execute(snapshots.select()).all()) == 1
        for name, table in COLLECTIONS.items():
            assert len(connection.execute(table.select()).all()) == len(getattr(original, name))
    assert store.load(identity) == original
    assert store.load(store.import_catalog(generate_catalog(seed=43))) == generate_catalog(seed=43)


@pytest.mark.parametrize(
    "name, column, parent_name",
    [
        ("offers", "restaurant_id", "restaurants"),
        ("quotes", "offer_id", "offers"),
        ("quotes", "area_id", "areas"),
        ("personas", "area_id", "areas"),
    ],
)
def test_composite_foreign_keys_do_not_cross_snapshots(database, name, column, parent_name):
    store = CatalogStore(database)
    first = store.import_catalog(generate_catalog())
    second = store.import_catalog(generate_catalog(seed=43))
    with database.engine.begin() as connection:
        # Parent exists globally, but belongs only to the first snapshot.
        parent = COLLECTIONS[parent_name]
        values = dict(
            connection.execute(parent.select().where(parent.c.snapshot_id == first))
            .mappings()
            .first()
        )
        values.update(id="only-first", position=999)
        connection.execute(parent.insert().values(**values))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        with database.engine.begin() as connection:
            table = COLLECTIONS[name]
            target = (
                connection.execute(table.select().where(table.c.snapshot_id == second))
                .mappings()
                .first()
            )
            statement = table.update()
            for key in table.primary_key.columns:
                statement = statement.where(key == target[key.name])
            connection.execute(statement.values(**{column: "only-first"}))


def test_failure_after_all_inserts_also_rolls_back(database, monkeypatch):
    import tasteloop.catalog_store as module

    def fail(_connection, _identity):
        raise RuntimeError("final verification failed")

    monkeypatch.setattr(module, "_load", fail)
    with pytest.raises(RuntimeError, match="final verification failed"):
        CatalogStore(database).import_catalog(generate_catalog())
    with database.engine.connect() as connection:
        for table in [snapshots, *COLLECTIONS.values()]:
            assert connection.execute(table.select()).all() == []


def test_corrupt_persisted_content_is_not_silently_repaired(database):
    store = CatalogStore(database)
    catalog = generate_catalog()
    identity = store.import_catalog(catalog)
    with database.engine.begin() as connection:
        connection.execute(
            offers.update().where(offers.c.snapshot_id == identity).values(price_cents=1)
        )
    with pytest.raises(SnapshotConflict):
        store.load(identity)
    with pytest.raises(SnapshotConflict):
        store.import_catalog(catalog)
    with database.engine.connect() as connection:
        assert set(connection.execute(select(offers.c.price_cents)).scalars()) == {1}


def test_schema_version_is_checked_and_incompatible_schema_is_preserved(database):
    initialize_schema(database)
    with database.engine.begin() as connection:
        connection.execute(schema_version.update().values(version=999))
    for action in (
        lambda: initialize_schema(database),
        lambda: CatalogStore(database).import_catalog(generate_catalog()),
        lambda: CatalogStore(database).load("missing"),
    ):
        with pytest.raises(SchemaMismatch):
            action()
    with database.engine.connect() as connection:
        assert connection.execute(select(schema_version.c.version)).scalar_one() == 999
        assert connection.execute(snapshots.select()).all() == []


def test_unversioned_nonempty_database_is_never_adopted(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "unknown.sqlite3"))
    db.initialize_storage()
    try:
        with db.engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE unrelated (id INTEGER)")
        with pytest.raises(SchemaMismatch):
            initialize_schema(db)
        with db.engine.connect() as connection:
            assert inspect(connection).get_table_names() == ["unrelated"]
    finally:
        db.close()


def test_schema_creation_failure_rolls_back_ddl_and_version(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "new.sqlite3"))
    db.initialize_storage()

    def fail(_conn, _cursor, statement, _params, _context, _many):
        if statement.startswith("INSERT INTO schema_version"):
            raise RuntimeError("schema failure")

    event.listen(db.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="schema failure"):
            initialize_schema(db)
        with db.engine.connect() as connection:
            assert inspect(connection).get_table_names() == []
    finally:
        event.remove(db.engine, "before_cursor_execute", fail)
        db.close()


def test_missing_schema_read_and_import_have_no_implicit_ddl(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "empty.sqlite3"))
    db.initialize_storage()
    try:
        with db.engine.connect() as connection:
            with pytest.raises(SchemaMismatch):
                require_schema(connection)
        with pytest.raises(SchemaMismatch):
            CatalogStore(db).import_catalog(generate_catalog())
        with db.engine.connect() as connection:
            assert inspect(connection).get_table_names() == []
    finally:
        db.close()


def test_integer_overflow_rolls_back_and_database_constraints_apply(database):
    data = generate_catalog().model_dump(mode="json")
    data["personas"][0]["max_total_cents"] = 2**63
    from tasteloop.catalog import Catalog

    with pytest.raises(ValueError, match="integer range"):
        CatalogStore(database).import_catalog(Catalog.model_validate(data))
    with database.engine.connect() as connection:
        for table in metadata.tables.values():
            if table is not schema_version:
                assert connection.execute(table.select()).all() == []
    CatalogStore(database).import_catalog(generate_catalog())
    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.execute(offers.update().values(price_cents=-1))


def stored_rows(database):
    with database.engine.connect() as connection:
        return {
            table.name: connection.execute(table.select().order_by(*table.primary_key.columns))
            .mappings()
            .all()
            for table in metadata.sorted_tables
        }


@pytest.mark.parametrize("invalid", [True, False])
@pytest.mark.parametrize(
    "collection, field",
    [
        ("offers", "price_cents"),
        ("quotes", "fee_cents"),
        ("personas", "max_total_cents"),
        ("quotes", "eta_minutes"),
        ("personas", "max_eta_minutes"),
    ],
)
def test_import_rejects_copied_boolean_integers_without_partial_writes(
    database, collection, field, invalid
):
    store = CatalogStore(database)
    original = generate_catalog()
    original_id = store.import_catalog(original)
    before = stored_rows(database)
    candidate = generate_catalog(seed=43)
    records = list(getattr(candidate, collection))
    records[0] = records[0].model_copy(update={field: invalid})
    candidate = candidate.model_copy(update={collection: tuple(records)})

    with pytest.raises(ValidationError) as error:
        store.import_catalog(candidate)
    assert any(
        item["loc"] == (collection, 0, field) and item["type"] == "int_type"
        for item in error.value.errors()
    )
    assert stored_rows(database) == before
    database.close()
    reopened = Database(database.config)
    try:
        assert stored_rows(reopened) == before
        assert (
            CatalogStore(reopened).load(original_id).model_dump_json() == original.model_dump_json()
        )
    finally:
        reopened.close()


@pytest.mark.parametrize("invalid", [True, False])
def test_invalid_persona_budget_cannot_propagate_to_private_profiles(database, invalid):
    catalog = generate_catalog()
    store = CatalogStore(database)
    original_id = store.import_catalog(catalog)
    sessions = SessionStore(database, clock=lambda: datetime(2026, 11, 5, tzinfo=UTC))
    a = sessions.create(original_id, "persona-01")
    b = sessions.create(original_id, "persona-02")
    before_a = sessions.read_profile(a.token)
    before_b = sessions.read_profile(b.token)
    before = stored_rows(database)
    candidate = generate_catalog(seed=43)
    candidate = candidate.model_copy(
        update={
            "personas": (
                candidate.personas[0].model_copy(update={"max_total_cents": invalid}),
                *candidate.personas[1:],
            )
        }
    )
    candidate_id = snapshot_id(candidate)
    with pytest.raises(ValidationError):
        store.import_catalog(candidate)
    # The rejected snapshot cannot become a source for a new private profile.
    with pytest.raises(KeyError):
        sessions.create(candidate_id, "persona-01")
    assert stored_rows(database) == before
    assert sessions.authenticate(a.token) == a.session
    assert sessions.authenticate(b.token) == b.session
    assert sessions.read_profile(a.token) == before_a
    assert sessions.read_profile(b.token) == before_b
    assert store.load(original_id).model_dump_json() == catalog.model_dump_json()
    # The valid path from the other snapshot remains usable after rejection.
    valid_id = store.import_catalog(generate_catalog(seed=43))
    c = sessions.create(valid_id, "persona-01")
    assert sessions.read_profile(c.token).max_total_cents == catalog.personas[0].max_total_cents
    assert sessions.read_profile(c.token).version == 1


def test_cli_initialization_and_import_are_explicit(tmp_path, monkeypatch):
    path = tmp_path / "cli.sqlite3"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(path))
    source = tmp_path / "catalog.json"
    source.write_text(generate_catalog().model_dump_json(), encoding="utf-8")
    for arguments in (
        ["init"],
        ["import", "--catalog", str(source)],
        ["import", "--catalog", str(source)],
    ):
        result = subprocess.run(
            [sys.executable, "-m", "tasteloop.catalog_store", *arguments],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    db = Database(DatabaseConfig(path))
    try:
        assert CatalogStore(db).load(result.stdout.strip()) == generate_catalog()
    finally:
        db.close()


def test_importing_persistence_modules_does_not_create_storage(tmp_path, monkeypatch):
    destination = tmp_path / "not-created" / "catalog.sqlite3"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(destination))
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "import tasteloop.catalog_schema; import tasteloop.catalog_store",
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert not destination.parent.exists()


def test_cli_rejects_init_with_catalog_before_creating_storage(tmp_path, monkeypatch):
    destination = tmp_path / "must-not-exist" / "catalog.sqlite3"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(destination))
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "tasteloop.catalog_store",
            "init",
            "--catalog",
            str(tmp_path / "missing.json"),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 2
    assert "init does not accept --catalog; use import --catalog FILE" in result.stderr
    assert result.stdout == ""
    assert not destination.parent.exists()
