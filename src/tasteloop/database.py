"""Explicit, synchronous SQLite infrastructure; no domain schema or import-time IO."""

import os
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session, sessionmaker


@dataclass(frozen=True)
class DatabaseConfig:
    path: Path
    timeout_seconds: float = 5.0

    def __post_init__(self) -> None:
        if not self.path.is_absolute():
            raise ValueError("database path must be absolute")
        if not 0 < self.timeout_seconds <= 30:
            raise ValueError("database timeout must be between 0 and 30 seconds")

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> "DatabaseConfig":
        env = os.environ if environ is None else environ
        if "TASTELOOP_DB_PATH" in env:
            return cls(Path(env["TASTELOOP_DB_PATH"]))
        if sys.platform == "win32":
            root = env.get("LOCALAPPDATA")
            if not root:
                raise ValueError("set LOCALAPPDATA or TASTELOOP_DB_PATH")
            base = Path(root)
        elif sys.platform == "darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(env.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
        return cls(base / "TasteLoop" / "tasteloop.sqlite3")


class Database:
    """Own one engine; give each caller an independent transactional ORM session.

    Construction is lazy. Normal connections require an existing file; only
    initialize_storage() may create directories and the SQLite file. Neither
    operation creates, migrates, or clears a domain schema.
    """

    def __init__(self, config: DatabaseConfig) -> None:
        self.config = config
        self.engine = self._engine("rw")
        self._sessions = sessionmaker(bind=self.engine)

    def _engine(self, mode: str):
        engine = create_engine(
            URL.create(
                "sqlite+pysqlite",
                database=self.config.path.as_uri(),
                query={"mode": mode, "uri": "true"},
            ),
            connect_args={
                "autocommit": False,
                "check_same_thread": False,
                "timeout": self.config.timeout_seconds,
            },
        )

        @event.listens_for(engine, "connect")
        def configure_connection(connection, _record):
            previous = connection.autocommit
            try:
                connection.autocommit = True
                cursor = connection.cursor()
                try:
                    cursor.execute("PRAGMA foreign_keys=ON")
                    if cursor.execute("PRAGMA foreign_keys").fetchone() != (1,):
                        raise RuntimeError("SQLite foreign key enforcement unavailable")
                finally:
                    cursor.close()
            finally:
                connection.autocommit = previous

        return engine

    def initialize_storage(self) -> None:
        """Explicitly create storage if missing; preserve any existing contents."""
        self.config.path.parent.mkdir(parents=True, exist_ok=True)
        engine = self._engine("rwc")
        try:
            with engine.connect() as connection:
                connection.exec_driver_sql("SELECT 1")
        finally:
            engine.dispose()

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        """Commit on success; rollback on failure; always close the session."""
        with self._sessions.begin() as session:
            yield session

    def close(self) -> None:
        self.engine.dispose()
