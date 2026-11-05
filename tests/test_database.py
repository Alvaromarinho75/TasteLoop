"""Real file-backed SQLite checks, without network or domain tables."""

import importlib
from contextlib import contextmanager, nullcontext
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from tasteloop.database import Database, DatabaseConfig


@pytest.fixture
def database(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "nested" / "space # banco.sqlite3"))
    db.initialize_storage()
    with db.engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql(
            "CREATE TABLE child (id INTEGER PRIMARY KEY, parent_id INTEGER "
            "NOT NULL REFERENCES parent(id))"
        )
    yield db
    db.close()


def test_configuration_and_import_do_not_create_storage(tmp_path, monkeypatch):
    path = tmp_path / "missing" / "db.sqlite3"
    monkeypatch.setenv("TASTELOOP_DB_PATH", str(path))
    import tasteloop.database as module

    importlib.reload(module)
    config = module.DatabaseConfig.from_environment()
    db = module.Database(config)
    assert config.path == path
    assert not path.parent.exists()
    with pytest.raises(OperationalError):
        with db.transaction() as session:
            session.execute(text("SELECT 1"))
    db.close()
    assert not path.parent.exists()


def test_paths_are_portable_and_invalid_configuration_is_rejected(tmp_path, monkeypatch):
    import tasteloop.database as module

    monkeypatch.setattr(module.sys, "platform", "win32")
    assert DatabaseConfig.from_environment({"LOCALAPPDATA": str(tmp_path)}).path == (
        tmp_path / "TasteLoop" / "tasteloop.sqlite3"
    )
    with pytest.raises(ValueError):
        DatabaseConfig.from_environment({})
    for path in (Path("relative.sqlite3"), Path("")):
        with pytest.raises(ValueError):
            DatabaseConfig(path)
    for timeout in (0, -1, 31, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            DatabaseConfig(tmp_path / "db.sqlite3", timeout)


def test_commit_rollback_and_reopen_preserve_only_committed_data(database):
    with database.transaction() as session:
        session.execute(text("INSERT INTO parent VALUES (1)"))
    with pytest.raises(IntegrityError):
        with database.transaction() as session:
            session.execute(text("INSERT INTO parent VALUES (2)"))
            session.execute(text("INSERT INTO child VALUES (1, 999)"))
    database.close()
    reopened = Database(database.config)
    try:
        reopened.initialize_storage()  # Reinitialization must preserve data.
        with reopened.transaction() as session:
            assert session.execute(text("SELECT id FROM parent")).scalars().all() == [1]
            assert session.execute(text("SELECT count(*) FROM child")).scalar_one() == 0
        assert reopened.engine.pool.checkedout() == 0
    finally:
        reopened.close()


def test_foreign_keys_on_distinct_connections(database):
    with database.engine.connect() as first, database.engine.connect() as second:
        assert first.connection.driver_connection is not second.connection.driver_connection
        for connection in (first, second):
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            with pytest.raises(IntegrityError):
                connection.exec_driver_sql("INSERT INTO child VALUES (1, 999)")
            connection.rollback()
    assert database.engine.pool.checkedout() == 0


def assert_transaction_releases_connection(database, transaction, fail):
    expected = pytest.raises(RuntimeError, match="abort session") if fail else nullcontext()
    with expected:
        with transaction() as session:
            assert session.execute(text("SELECT 1")).scalar_one() == 1
            assert database.engine.pool.checkedout() == 1
            if fail:
                raise RuntimeError("abort session")
    assert database.engine.pool.checkedout() == 0, "session leaked a connection"


@pytest.mark.parametrize("fail", [False, True], ids=["success", "exception"])
def test_session_releases_acquired_connection(database, fail):
    assert_transaction_releases_connection(database, database.transaction, fail)


@pytest.mark.parametrize("fail", [False, True], ids=["success", "exception"])
def test_lifecycle_assertions_detect_unclosed_session(database, fail):
    leaked_sessions = []  # Keep references so garbage collection cannot mask the leak.

    @contextmanager
    def broken_transaction():
        session = Session(database.engine)
        leaked_sessions.append(session)
        yield session  # Reviewer regression: neither transaction handling nor close.

    try:
        with pytest.raises(AssertionError, match="session leaked a connection"):
            assert_transaction_releases_connection(database, broken_transaction, fail)
    finally:
        for session in leaked_sessions:
            session.close()
    assert database.engine.pool.checkedout() == 0


def test_sessions_acquire_independent_connections(database):
    with database.transaction() as first, database.transaction() as second:
        assert first is not second
        assert first.execute(text("SELECT 1")).scalar_one() == 1
        assert second.execute(text("SELECT 1")).scalar_one() == 1
        assert first.connection().connection.driver_connection is not (
            second.connection().connection.driver_connection
        )
        assert database.engine.pool.checkedout() == 2
    assert database.engine.pool.checkedout() == 0


def test_ddl_rolls_back_on_failure(database):
    with pytest.raises(RuntimeError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql("CREATE TABLE transient_table (id INTEGER)")
            raise RuntimeError("abort")
    with database.engine.connect() as connection:
        assert (
            connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE name='transient_table'"
            ).first()
            is None
        )
