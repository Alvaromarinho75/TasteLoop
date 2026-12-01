"""Offline multi-turn conversation orchestration with process-local state."""

import re
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from threading import Lock
from typing import Literal

from tasteloop.catalog_store import snapshot_id
from tasteloop.conversation_intent import Question, UnsupportedReason, interpret_turn
from tasteloop.eligibility import Constraints
from tasteloop.recommendations import (
    RecommendationRequest,
    RecommendationResponse,
    RecommendationService,
)
from tasteloop.sessions import DemoSession, SessionUnavailable

_ID = re.compile(r"[0-9a-f]{32}")
_IDLE_TTL = timedelta(minutes=15)
_TURN_LIMIT = 20
_SESSION_CAPACITY = 4
_PROCESS_CAPACITY = 128


class ConversationUnavailable(ValueError):
    """The conversation is unavailable to the authorized session."""


class ConversationConflict(ValueError):
    """A stale revision, conflicting transition or changed context."""


class ConversationCapacityExceeded(ValueError):
    """The conversation capacity has been reached."""


@dataclass(frozen=True)
class ConversationOutcome:
    status: Literal["clarify", "unsupported", "ready", "empty", "fallback"]
    offer_ids: tuple[str, ...] = ()
    clarification: Question | None = None
    unsupported_reason: UnsupportedReason | None = None


@dataclass(frozen=True)
class ConversationResponse:
    conversation_id: str | None
    revision: int | None
    outcome: ConversationOutcome
    recommendation: RecommendationResponse | None = None
    protocol_version: Literal["conversation-v1"] = "conversation-v1"
    mode: Literal["rules_offline"] = "rules_offline"


@dataclass(frozen=True)
class _State:
    revision: int
    snapshot_id: str
    profile_version: int
    confirmed: Constraints
    draft: Constraints | None
    pending: tuple[Question, ...]


@dataclass
class _Slot:
    owner: str
    expires_at: datetime
    state: _State | None = None
    reservation: object | None = None
    publishing: bool = False


def _validate_reference(conversation_id: str, revision: int) -> None:
    if (
        type(conversation_id) is not str
        or not _ID.fullmatch(conversation_id)
        or type(revision) is not int
        or not 1 <= revision <= _TURN_LIMIT
    ):
        raise ValueError("Invalid conversation reference")


class ConversationService:
    """One instance per process. Tokens remain the only session credential."""

    def __init__(self, recommendations: RecommendationService):
        self.recommendations = recommendations
        self.store = recommendations.store
        self._slots: dict[str, _Slot] = {}
        self._lock = Lock()

    def _sweep(self, now: datetime) -> None:
        for key in [
            key
            for key, slot in self._slots.items()
            if not slot.publishing and now >= slot.expires_at
        ]:
            del self._slots[key]

    def _lookup(self, session: DemoSession, key: str, revision: int) -> _Slot:
        slot = self._slots.get(key)
        if slot is None or slot.owner != session.id or slot.state is None:
            raise ConversationUnavailable("Conversation unavailable")
        if slot.state.revision != revision:
            raise ConversationConflict("Conversation revision conflict")
        return slot

    def _reserve(
        self, session: DemoSession, key: str | None, revision: int | None
    ) -> tuple[str, _Slot, object]:
        with self._lock:
            now = self.store.clock()
            if not session.created_at <= now < session.expires_at:
                raise SessionUnavailable("session unavailable")
            self._sweep(now)
            if key is None:
                owned = sum(slot.owner == session.id for slot in self._slots.values())
                if owned >= _SESSION_CAPACITY or len(self._slots) >= _PROCESS_CAPACITY:
                    raise ConversationCapacityExceeded("Conversation capacity exceeded")
                key = secrets.token_hex(16)
                while key in self._slots:
                    key = secrets.token_hex(16)
                slot = _Slot(session.id, min(now + _IDLE_TTL, session.expires_at))
                self._slots[key] = slot
            else:
                assert revision is not None
                slot = self._lookup(session, key, revision)
                if slot.reservation is not None:
                    raise ConversationConflict("Conversation revision conflict")
                if revision == _TURN_LIMIT:
                    raise ConversationConflict("Conversation turn limit reached")
            reservation = object()
            slot.reservation = reservation
            return key, slot, reservation

    def _publish(
        self,
        session: DemoSession,
        key: str,
        slot: _Slot,
        reservation: object,
        state: _State | None,
        record_exposure: Callable[[], None] | None = None,
    ) -> None:
        with self._lock:
            now = self.store.clock()
            if not session.created_at <= now < session.expires_at:
                raise SessionUnavailable("session unavailable")
            self._sweep(now)
            if self._slots.get(key) is not slot:
                raise ConversationUnavailable("Conversation unavailable")
            if slot.reservation is not reservation:
                raise ConversationConflict("Conversation revision conflict")
            if state is None:
                return
            # The session lock still orders this logical publication against reset
            # and revocation. Pin the slot while SQLite runs outside the map lock.
            slot.publishing = True
        try:
            if record_exposure is not None:
                record_exposure()
            with self._lock:
                slot.state = state
                slot.expires_at = min(now + _IDLE_TTL, session.expires_at)
                slot.reservation = None
        finally:
            with self._lock:
                slot.publishing = False

    def send(
        self,
        token: str,
        message: str,
        *,
        conversation_id: str | None = None,
        revision: int | None = None,
        before_publish: Callable[[RecommendationResponse], None] | None = None,
    ) -> ConversationResponse:
        session = self.store.authenticate(token)
        if conversation_id is not None or revision is not None:
            _validate_reference(conversation_id, revision)
        if type(message) is not str or not 1 <= len(message) <= 500 or not message.strip():
            raise ValueError("Invalid conversation message")

        initial_intent = interpret_turn(message) if conversation_id is None else None
        if initial_intent is not None and initial_intent.unsupported_reason is not None:
            with self.store.coordinate(token):
                self.store.authenticate(token)
                return ConversationResponse(
                    None,
                    None,
                    ConversationOutcome(
                        "unsupported", unsupported_reason=initial_intent.unsupported_reason
                    ),
                )

        with self.store.coordinate(token):
            session = self.store.authenticate(token)
            key, slot, reservation = self._reserve(session, conversation_id, revision)
        try:
            catalog, profile = view = self.store.read_catalog_profile(token)
            catalog_id = snapshot_id(catalog)
            if catalog_id != session.snapshot_id:
                raise ValueError("Conversation data changed during turn")
            prior = slot.state
            if prior is not None and (prior.snapshot_id, prior.profile_version) != (
                catalog_id,
                profile.version,
            ):
                raise ConversationConflict("Conversation context changed")

            intent = initial_intent or interpret_turn(
                message, pending=prior.pending if prior else ()
            )
            recommendation = None
            state = None
            if intent.unsupported_reason is not None:
                outcome = ConversationOutcome(
                    "unsupported", unsupported_reason=intent.unsupported_reason
                )
            else:
                confirmed = prior.confirmed if prior else Constraints()
                base = prior.draft if prior and prior.draft is not None else confirmed
                proposed = Constraints.model_validate(base.model_dump() | intent.edits)
                pending = intent.pending
                if proposed.area_id is not None and not any(
                    area.id == proposed.area_id for area in catalog.areas
                ):
                    # Keep the other draft edits and require a supported area.
                    pending = tuple(q for q in pending if q != "area")
                    position = len(pending) - int("vegetarian" in pending)
                    pending = (*pending[:position], "area", *pending[position:])
                    proposed = Constraints.model_validate(proposed.model_dump() | {"area_id": None})

                next_revision = (revision or 0) + 1
                if pending:
                    state = _State(
                        next_revision, catalog_id, profile.version, confirmed, proposed, pending
                    )
                    outcome = ConversationOutcome("clarify", clarification=pending[0])
                else:
                    request = RecommendationRequest(policy="B", **proposed.model_dump())
                    recommendation = self.recommendations.recommend(
                        token, request, expected_view=view
                    )
                    result = recommendation.results[0]
                    state = _State(next_revision, catalog_id, profile.version, proposed, None, ())
                    outcome = ConversationOutcome(
                        result.status, tuple(item.offer_id for item in result.items)
                    )

            response = ConversationResponse(
                key, state.revision if state else revision, outcome, recommendation
            )
            with self.store.coordinate(token):
                if self.store.read_catalog_profile(token) != view:
                    raise ValueError("Conversation data changed during turn")
                record = None
                if recommendation is not None and before_publish is not None:
                    record = partial(before_publish, recommendation)
                self._publish(session, key, slot, reservation, state, record)
            return response
        finally:
            with self._lock:
                if self._slots.get(key) is slot and slot.reservation is reservation:
                    if slot.state is None:
                        del self._slots[key]
                    else:
                        slot.reservation = None

    def reset(self, token: str, conversation_id: str, revision: int) -> None:
        _validate_reference(conversation_id, revision)
        with self.store.coordinate(token):
            session = self.store.authenticate(token)
            with self._lock:
                now = self.store.clock()
                if not session.created_at <= now < session.expires_at:
                    raise SessionUnavailable("session unavailable")
                self._sweep(now)
                self._lookup(session, conversation_id, revision)
                del self._slots[conversation_id]

    def delete_session(self, token: str) -> None:
        """Revoke the session and purge every slot before releasing its coordination lock."""
        with self.store.coordinate(token):
            session = self.store.authenticate(token)
            self.store.delete(token)
            with self._lock:
                for key in [key for key, slot in self._slots.items() if slot.owner == session.id]:
                    del self._slots[key]
