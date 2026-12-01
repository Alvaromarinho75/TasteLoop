"""Token-authorized session/profile persistence; no HTTP or synthetic clock."""

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import RLock
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool

from tasteloop.catalog import Identifier, Minutes, Text, require_utc
from tasteloop.catalog_schema import areas, profiles, require_schema, sessions
from tasteloop.catalog_store import _load, timestamp
from tasteloop.database import Database
from tasteloop.pricing import MAX_CENTS, validate_cents

SESSION_TTL = timedelta(hours=24)


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    area_id: Identifier
    max_total_cents: Annotated[int, Field(strict=True), AfterValidator(validate_cents)]
    max_eta_minutes: Annotated[Minutes, Field(le=MAX_CENTS)]
    vegetarian_required: StrictBool | None
    preferred_categories: tuple[Text, ...]


class PreferenceProfile(Preferences):
    version: Annotated[int, Field(strict=True, gt=0, le=MAX_CENTS)]
    derived_weights: dict[str, float]


@dataclass(frozen=True)
class DemoSession:
    id: str
    snapshot_id: str
    persona_id: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class CreatedSession:
    session: DemoSession
    token: str = field(repr=False)


class SessionUnavailable(ValueError):
    """Missing, invalid, deleted, or expired bearer credential."""


def utc_now() -> datetime:
    return datetime.now(UTC)


def _digest(token: str) -> str:
    if type(token) is not str or re.fullmatch(r"[A-Za-z0-9_-]{43}", token) is None:
        raise SessionUnavailable("session unavailable")
    return sha256(token.encode("ascii")).hexdigest()


def _view(row) -> DemoSession:
    return DemoSession(
        id=row["id"],
        snapshot_id=row["snapshot_id"],
        persona_id=row["persona_id"],
        created_at=require_utc(datetime.fromisoformat(row["created_at"])),
        expires_at=require_utc(datetime.fromisoformat(row["expires_at"])),
    )


class SessionStore:
    """Every private operation authenticates inside its transaction.

    The clock is server configuration, never a client timestamp. No operation
    accepts a target session ID; internal IDs alone cannot authorize access.
    """

    def __init__(self, database: Database, *, clock: Callable[[], datetime] = utc_now):
        self.database = database
        self.clock = clock
        self._session_locks = tuple(RLock() for _ in range(64))

    def coordinate(self, token: str):
        """Serialize final publication and private writes for one token in this store."""
        # Bounded striping avoids retaining one lock for every historical session.
        return self._session_locks[int(_digest(token)[:2], 16) % len(self._session_locks)]

    def _now(self) -> datetime:
        value = self.clock()
        if not isinstance(value, datetime):
            raise TypeError("session clock must return a UTC datetime")
        return require_utc(value)

    def _authorize(self, connection, token: str) -> DemoSession:
        digest = _digest(token)
        row = connection.execute(sessions.select().where(sessions.c.token_hash == digest))
        row = row.mappings().first()
        if row is None:
            raise SessionUnavailable("session unavailable")
        session = _view(row)
        if not session.created_at <= self._now() < session.expires_at:
            raise SessionUnavailable("session unavailable")
        return session

    def create(self, snapshot_id: str, persona_id: str) -> CreatedSession:
        with self.database.engine.begin() as connection:
            require_schema(connection)
            catalog = _load(connection, snapshot_id)
            persona = next((p for p in catalog.personas if p.id == persona_id), None)
            if persona is None:
                raise ValueError("unknown catalog persona")
            preferences = Preferences.model_validate(persona.model_dump(exclude={"id", "name"}))
            created_at = self._now()
            try:
                expires_at = created_at + SESSION_TTL
            except OverflowError as error:
                raise ValueError("session clock cannot represent a 24-hour expiry") from error
            token = secrets.token_urlsafe(32)
            session = DemoSession(
                secrets.token_hex(16), snapshot_id, persona_id, created_at, expires_at
            )
            connection.execute(
                sessions.insert().values(
                    id=session.id,
                    token_hash=_digest(token),
                    snapshot_id=snapshot_id,
                    persona_id=persona_id,
                    created_at=timestamp(created_at),
                    expires_at=timestamp(expires_at),
                )
            )
            connection.execute(
                profiles.insert().values(
                    session_id=session.id,
                    snapshot_id=snapshot_id,
                    **preferences.model_dump(),
                    derived_weights={},
                    version=1,
                )
            )
        return CreatedSession(session, token)

    def authenticate(self, token: str) -> DemoSession:
        with self.database.engine.begin() as connection:
            require_schema(connection)
            return self._authorize(connection, token)

    def read_profile(self, token: str) -> PreferenceProfile:
        with self.database.engine.begin() as connection:
            require_schema(connection)
            session = self._authorize(connection, token)
            row = (
                connection.execute(profiles.select().where(profiles.c.session_id == session.id))
                .mappings()
                .one()
            )
            return PreferenceProfile.model_validate(
                {
                    key: value
                    for key, value in row.items()
                    if key not in ("session_id", "snapshot_id")
                }
            )

    def read_catalog_profile(self, token: str):
        """Read the authorized snapshot and profile in one SQLite transaction.

        No caller-selected snapshot, clock or target identity. Authorization is
        checked at this read; returned data does not grant future authorization.
        """
        with self.database.engine.begin() as connection:
            require_schema(connection)
            session = self._authorize(connection, token)
            catalog = _load(connection, session.snapshot_id)
            row = (
                connection.execute(profiles.select().where(profiles.c.session_id == session.id))
                .mappings()
                .one()
            )
            profile = PreferenceProfile.model_validate(
                {
                    key: value
                    for key, value in row.items()
                    if key not in ("session_id", "snapshot_id")
                }
            )
            return catalog, profile

    def replace_preferences(self, token: str, preferences: Preferences) -> None:
        # Validate raw Python values: JSON serialization can turn a bool in an
        # unvalidated int field into 1, hiding an invalid input before validation.
        preferences = Preferences.model_validate(dict(preferences))
        with self.coordinate(token), self.database.engine.begin() as connection:
            require_schema(connection)
            session = self._authorize(connection, token)
            area = connection.execute(
                areas.select().where(
                    areas.c.snapshot_id == session.snapshot_id,
                    areas.c.id == preferences.area_id,
                )
            ).first()
            if area is None:
                raise ValueError("area does not belong to the session snapshot")
            connection.execute(
                profiles.update()
                .where(profiles.c.session_id == session.id)
                .values(**preferences.model_dump(), version=profiles.c.version + 1)
            )

    def delete(self, token: str) -> None:
        with self.coordinate(token), self.database.engine.begin() as connection:
            require_schema(connection)
            session = self._authorize(connection, token)
            connection.execute(sessions.delete().where(sessions.c.id == session.id))
