"""Session-owned exposures and atomic, idempotent feedback for the local demo."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from secrets import token_hex
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.engine import Connection

from tasteloop.catalog import Identifier
from tasteloop.catalog_schema import (
    exposed_offers,
    exposures,
    feedback_events,
    offers,
    profiles,
    require_schema,
    restaurants,
)
from tasteloop.catalog_store import timestamp
from tasteloop.recommendations import RecommendationResponse
from tasteloop.sessions import DemoSession, SessionStore

OpaqueId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
POINTS = {"click": 1, "simulated_choice": 8, "like": 10, "dislike": -10}


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    event_id: OpaqueId
    exposure_id: OpaqueId
    offer_id: Annotated[Identifier, Field(max_length=128)]
    policy: Literal["A", "B"]
    kind: Literal["click", "simulated_choice", "like", "dislike"]


class FeedbackReceipt(BaseModel):
    event_id: OpaqueId
    applied: bool
    weight_delta: float
    profile_version: int


class FeedbackTargetUnavailable(ValueError):
    """Unknown or unauthorized displayed offer."""


class FeedbackConflict(ValueError):
    """The event identity already belongs to a different interaction."""


class ExposureContextChanged(ValueError):
    """The profile changed before the list could be served."""


class FeedbackService:
    def __init__(self, store: SessionStore):
        self.store = store

    @contextmanager
    def _write(self, token: str) -> Iterator[tuple[Connection, DemoSession]]:
        with self.store.coordinate(token), self.store.database.engine.begin() as connection:
            # Acquire SQLite's writer reservation before any transactional read.
            # This serializes separate connections/processes without upgrading
            # a shared read lock while another connection is already writing.
            connection.exec_driver_sql("UPDATE schema_version SET version = version WHERE 0")
            require_schema(connection)
            yield connection, self.store._authorize(connection, token)

    def expose(
        self,
        token: str,
        response: RecommendationResponse,
        *,
        source: Literal["form", "conversation"],
    ) -> str:
        identity = token_hex(16)
        with self._write(token) as (connection, session):
            version = connection.execute(
                select(profiles.c.version).where(profiles.c.session_id == session.id)
            ).scalar_one()
            if (session.snapshot_id, version) != (response.snapshot_id, response.profile_version):
                raise ExposureContextChanged
            context = response.model_dump(mode="json", exclude={"results"})
            context["lists"] = [result.model_dump(exclude={"items"}) for result in response.results]
            connection.execute(
                exposures.insert().values(
                    id=identity,
                    session_id=session.id,
                    snapshot_id=session.snapshot_id,
                    source=source,
                    shown_at=timestamp(self.store._now()),
                    context=context,
                )
            )
            rows = [
                {
                    "exposure_id": identity,
                    "snapshot_id": session.snapshot_id,
                    "policy": result.requested_policy,
                    "offer_id": item.offer_id,
                    "position": item.position,
                }
                for result in response.results
                for item in result.items
            ]
            if rows:
                connection.execute(exposed_offers.insert(), rows)
        return identity

    def submit(self, token: str, request: FeedbackRequest) -> FeedbackReceipt:
        fields = request.model_dump(exclude={"event_id"})
        with self._write(token) as (connection, session):
            existing = (
                connection.execute(
                    select(feedback_events).where(
                        feedback_events.c.session_id == session.id,
                        feedback_events.c.event_id == request.event_id,
                    )
                )
                .mappings()
                .one_or_none()
            )
            if existing is not None:
                if any(existing[key] != value for key, value in fields.items()):
                    raise FeedbackConflict
                return self._receipt(
                    request.event_id, existing["points"], existing["profile_version"]
                )

            categories = connection.execute(
                select(restaurants.c.categories)
                .select_from(
                    exposed_offers.join(exposures)
                    .join(
                        offers,
                        and_(
                            offers.c.snapshot_id == exposed_offers.c.snapshot_id,
                            offers.c.id == exposed_offers.c.offer_id,
                        ),
                    )
                    .join(
                        restaurants,
                        and_(
                            restaurants.c.snapshot_id == offers.c.snapshot_id,
                            restaurants.c.id == offers.c.restaurant_id,
                        ),
                    )
                )
                .where(
                    exposures.c.session_id == session.id,
                    exposed_offers.c.exposure_id == request.exposure_id,
                    exposed_offers.c.policy == request.policy,
                    exposed_offers.c.offer_id == request.offer_id,
                )
            ).scalar_one_or_none()
            if categories is None:
                raise FeedbackTargetUnavailable

            now = self.store._now()
            day = now.replace(hour=0, minute=0, second=0, microsecond=0)
            repeated = (
                connection.execute(
                    select(feedback_events.c.event_id)
                    .where(
                        feedback_events.c.session_id == session.id,
                        feedback_events.c.offer_id == request.offer_id,
                        feedback_events.c.kind == request.kind,
                        feedback_events.c.occurred_at >= timestamp(day),
                        feedback_events.c.occurred_at < timestamp(day + timedelta(days=1)),
                        feedback_events.c.points != 0,
                    )
                    .limit(1)
                ).first()
                is not None
            )
            points = 0 if repeated else POINTS[request.kind]
            weights, version = connection.execute(
                select(profiles.c.derived_weights, profiles.c.version).where(
                    profiles.c.session_id == session.id
                )
            ).one()
            if points:
                weights = dict(weights)
                for category in set(categories):
                    value = round(weights.get(category, 0.0) + points / 10, 1)
                    if value:
                        weights[category] = value
                    else:
                        weights.pop(category, None)
                version += 1
                connection.execute(
                    profiles.update()
                    .where(profiles.c.session_id == session.id)
                    .values(derived_weights=weights, version=version)
                )
            connection.execute(
                feedback_events.insert().values(
                    session_id=session.id,
                    event_id=request.event_id,
                    occurred_at=timestamp(now),
                    points=points,
                    profile_version=version,
                    **fields,
                )
            )
            return self._receipt(request.event_id, points, version)

    @staticmethod
    def _receipt(event_id: str, points: int, version: int) -> FeedbackReceipt:
        return FeedbackReceipt(
            event_id=event_id,
            applied=points != 0,
            weight_delta=points / 10,
            profile_version=version,
        )
