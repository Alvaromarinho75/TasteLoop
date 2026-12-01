"""Acceptance tests for the offline conversation service and its B integration."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest

from tasteloop import conversations, recommendations
from tasteloop.catalog import DeliveryQuote, MealOffer, Restaurant
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.conversations import (
    ConversationCapacityExceeded,
    ConversationConflict,
    ConversationService,
    ConversationUnavailable,
)
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.popularity_fixture import bind_popularity, generate_popularity
from tasteloop.recommendations import PopularityFiles, RecommendationRequest, RecommendationService
from tasteloop.sessions import Preferences, SessionStore, SessionUnavailable


@pytest.fixture
def setup(tmp_path, monkeypatch):
    database = Database(DatabaseConfig(tmp_path / "conversation.sqlite3"))
    database.initialize_storage()
    initialize_schema(database)
    catalog = generate_catalog()
    snapshot = CatalogStore(database).import_catalog(catalog)
    clock = [datetime(2026, 11, 30, tzinfo=UTC)]
    store = SessionStore(database, clock=lambda: clock[0])
    token = store.create(snapshot, "persona-01").token
    store.replace_preferences(
        token,
        Preferences(
            area_id="demo-central",
            max_total_cents=5000,
            max_eta_minutes=45,
            vegetarian_required=False,
            preferred_categories=("italiana",),
        ),
    )
    monkeypatch.delenv("TASTELOOP_POPULARITY_DIR", raising=False)
    service = ConversationService(RecommendationService(store, PopularityFiles()))
    try:
        yield service, token, clock, snapshot
    finally:
        database.close()


def reply(service, token, previous, message):
    return service.send(
        token, message, conversation_id=previous.conversation_id, revision=previous.revision
    )


def test_two_turn_demo_matches_direct_b_including_candidates_and_internal_ranking(
    setup, monkeypatch, capsys
):
    service, token, _, _ = setup
    runs = []
    render = recommendations._render

    def record(run):
        runs.append(run)
        return render(run)

    monkeypatch.setattr(recommendations, "_render", record)
    first = service.send(token, "Até 30, no Norte")
    assert (first.outcome.status, first.outcome.clarification) == ("clarify", "budget_or_eta")
    assert first.revision == 1
    assert re.fullmatch("[0-9a-f]{32}", first.conversation_id)
    assert first.recommendation is None
    assert not runs

    second = reply(service, token, first, "30 min")
    assert second.revision == 2
    assert second.conversation_id == first.conversation_id
    assert second.mode == "rules_offline"
    direct = service.recommendations.recommend(
        token, RecommendationRequest(policy="B", area_id="demo-north", max_eta_minutes=30)
    )
    assert second.recommendation == direct
    assert second.outcome.status == direct.results[0].status == "ready"
    assert second.outcome.offer_ids == tuple(item.offer_id for item in direct.results[0].items)
    assert (direct.effective_context.area_id, direct.effective_context.max_eta_minutes) == (
        "demo-north",
        30,
    )
    assert direct.effective_context.max_total_cents == 5000
    assert direct.effective_context.vegetarian_required is False
    assert len(runs) == 2
    c_run, b_run = runs
    c_ids = tuple(item.offer.id for item in c_run.eligible.candidates)
    b_ids = tuple(item.offer.id for item in b_run.eligible.candidates)
    c_rank = tuple(item.candidate.offer.id for item in c_run.rankings[0].items)
    b_rank = tuple(item.candidate.offer.id for item in b_run.rankings[0].items)
    assert len(c_ids) > 5
    assert c_ids == b_ids
    assert c_rank == b_rank
    assert c_run == b_run
    with capsys.disabled():
        print(
            f"\n4A: clarify/{first.outcome.clarification}, B=0 -> {second.outcome.status}; "
            f"{len(c_ids)} eligible; display={second.outcome.offer_ids}; "
            f"B parity (eligible/rank/facts)=yes"
        )


def test_empty_is_committed_and_failed_or_refused_turn_preserves_draft(setup, monkeypatch):
    service, token, _, _ = setup
    first = service.send(token, "R$ 0, no Norte")
    assert first.outcome.status == "empty"
    assert first.outcome.offer_ids == ()
    second = reply(service, token, first, "Até 30")
    assert second.outcome.clarification == "budget_or_eta"
    refusal = reply(service, token, second, "Agora R$ 60 e sou alérgico")
    assert refusal.outcome.unsupported_reason == "unsupported_constraint"
    assert refusal.revision == second.revision
    assert refusal.recommendation is None

    def broken_fixture(catalog):
        raise FileNotFoundError("fixture missing")

    with monkeypatch.context() as m:
        m.setattr(service.recommendations.popularity, "load", broken_fixture)
        with pytest.raises(FileNotFoundError):
            reply(service, token, second, "R$ 50")
    third = reply(service, token, second, "30 min")
    assert third.revision == 3
    assert third.outcome.status == "empty"
    context = third.recommendation.effective_context
    assert (context.area_id, context.max_total_cents, context.max_eta_minutes) == (
        "demo-north",
        0,
        30,
    )
    final = reply(service, token, third, "Usar o orçamento do perfil")
    assert final.recommendation.effective_context.max_total_cents == 5000


def test_fallback_uses_a_and_profile_keeps_vegetarian_floor(setup):
    service, token, _, _ = setup
    profile = service.store.read_profile(token)
    service.store.replace_preferences(
        token,
        Preferences.model_validate(
            profile.model_dump(exclude={"version", "derived_weights"})
            | {"preferred_categories": ("desconhecida",), "vegetarian_required": True}
        ),
    )
    response = service.send(token, "Até R$ 200 e entrega em até 100 minutos")
    response = reply(service, token, response, "Não precisa ser vegetariano")
    result = response.recommendation.results[0]
    assert response.outcome.status == "fallback"
    assert result.applied_policy == "A"
    assert result.fallback_reason == "no_usable_preferences"
    assert response.recommendation.effective_context.vegetarian_required is True
    assert result.items and all(item.vegetarian_status == "yes" for item in result.items)


def test_unknown_area_in_authorized_snapshot_requires_correction(setup, monkeypatch):
    service, _, _, _ = setup
    catalog = generate_catalog(seed=43)
    catalog = catalog.model_copy(
        update={
            "areas": tuple(a for a in catalog.areas if a.id != "demo-north"),
            "quotes": tuple(q for q in catalog.quotes if q.area_id != "demo-north"),
            "personas": tuple(p for p in catalog.personas if p.area_id != "demo-north"),
        }
    )
    snapshot = CatalogStore(service.store.database).import_catalog(catalog)
    token = service.store.create(snapshot, "persona-01").token
    monkeypatch.setattr(
        service.recommendations.popularity,
        "load",
        lambda catalog: bind_popularity(catalog, generate_popularity(catalog)),
    )
    first = service.send(token, "Até R$ 50, no Norte")
    assert first.outcome.clarification == "area"
    assert first.recommendation is None
    still = reply(service, token, first, "30 min")
    assert still.outcome.clarification == "area"
    last = reply(service, token, still, "Centro")
    assert last.recommendation.snapshot_id == snapshot
    context = last.recommendation.effective_context
    assert (context.area_id, context.max_total_cents, context.max_eta_minutes) == (
        "demo-central",
        5000,
        30,
    )


def test_revision_limit_reset_isolation_and_restart(setup):
    service, token, _, snapshot = setup
    other = service.store.create(snapshot, "persona-01").token
    first = service.send(token, "Até 30")
    with pytest.raises(ConversationUnavailable, match="Conversation unavailable"):
        reply(service, other, first, "30 min")
    restarted = ConversationService(service.recommendations)
    with pytest.raises(ConversationUnavailable, match="Conversation unavailable"):
        reply(restarted, token, first, "30 min")

    latest = reply(service, token, first, "sim")
    with pytest.raises(ConversationConflict, match="revision"):
        reply(service, token, first, "30 min")
    for _ in range(18):
        latest = reply(service, token, latest, "sim")
    assert latest.revision == 20
    with pytest.raises(ConversationConflict, match="turn limit"):
        reply(service, token, latest, "30 min")
    service.reset(token, latest.conversation_id, latest.revision)
    with pytest.raises(ConversationUnavailable):
        reply(service, token, latest, "30 min")


def test_ttl_refresh_refusal_and_absolute_session_expiry(setup):
    service, token, clock, snapshot = setup
    start = clock[0]
    first = service.send(token, "Até 30")
    clock[0] += timedelta(minutes=14)
    second = reply(service, token, first, "sim")
    clock[0] += timedelta(minutes=14)
    assert reply(service, token, second, "compre no meu cartão").revision == 2
    clock[0] += timedelta(minutes=1)
    with pytest.raises(ConversationUnavailable):
        reply(service, token, second, "30 min")

    clock[0] = start + timedelta(hours=1)
    created = service.store.create(snapshot, "persona-01")
    clock[0] = created.session.expires_at - timedelta(minutes=1)
    first = service.send(created.token, "Até 30")
    clock[0] += timedelta(minutes=1)
    with pytest.raises(SessionUnavailable):
        reply(service, created.token, first, "30 min")


def test_capacity_counts_inflight_reservations_and_releases_expired_slots(setup, monkeypatch):
    service, token, clock, snapshot = setup
    other = service.store.create(snapshot, "persona-01").token
    monkeypatch.setattr(conversations, "_PROCESS_CAPACITY", 5)
    for _ in range(3):
        service.send(token, "Até 30")
    service.send(other, "Até 30")
    entered, release = Event(), Event()
    load = service.recommendations.popularity.load

    def pause(catalog):
        entered.set()
        assert release.wait(5)
        return load(catalog)

    monkeypatch.setattr(service.recommendations.popularity, "load", pause)
    with ThreadPoolExecutor() as pool:
        future = pool.submit(service.send, token, "R$ 50")
        try:
            assert entered.wait(5)
            with pytest.raises(ConversationCapacityExceeded):
                service.send(token, "Até 30")
            with pytest.raises(ConversationCapacityExceeded):
                service.send(other, "Até 30")
        finally:
            release.set()
        future.result(timeout=5)
    assert service.send(token, "compre").revision is None
    clock[0] += timedelta(minutes=15)
    assert service.send(other, "Até 30").revision == 1


@pytest.mark.parametrize("invalidate", ["reset", "revoke", "expire"])
def test_inflight_turn_cannot_publish_after_invalidation(setup, monkeypatch, invalidate):
    service, token, clock, _ = setup
    if invalidate == "expire":
        clock[0] += timedelta(hours=23, minutes=59)
    first = service.send(token, "Até 30")
    entered, release = Event(), Event()
    load = service.recommendations.popularity.load

    def pause(catalog):
        entered.set()
        assert release.wait(5)
        return load(catalog)

    monkeypatch.setattr(service.recommendations.popularity, "load", pause)
    with ThreadPoolExecutor() as pool:
        future = pool.submit(reply, service, token, first, "30 min")
        try:
            assert entered.wait(5)
            with pytest.raises(ConversationConflict, match="revision"):
                reply(service, token, first, "R$ 50")
            if invalidate == "reset":
                service.reset(token, first.conversation_id, first.revision)
                assert service.send(token, "Até 30").conversation_id != first.conversation_id
            elif invalidate == "revoke":
                service.store.delete(token)
            else:
                clock[0] += timedelta(minutes=1)
        finally:
            release.set()
        error = ConversationUnavailable if invalidate == "reset" else SessionUnavailable
        with pytest.raises(error):
            future.result(timeout=5)


def test_profile_change_between_turns_and_immediately_before_b_is_rejected(setup, monkeypatch):
    service, token, _, _ = setup
    profile = service.store.read_profile(token)
    prefs = Preferences.model_validate(profile.model_dump(exclude={"version", "derived_weights"}))
    first = service.send(token, "Até 30")

    recommend = service.recommendations.recommend

    def change_before_b(token, request, *, expected_view):
        service.store.replace_preferences(token, prefs)
        return recommend(token, request, expected_view=expected_view)

    with monkeypatch.context() as m:
        m.setattr(service.recommendations, "recommend", change_before_b)
        with pytest.raises(ValueError, match="before ranking"):
            reply(service, token, first, "30 min")
    with pytest.raises(ConversationConflict, match="context changed"):
        reply(service, token, first, "30 min")
    service.reset(token, first.conversation_id, first.revision)
    assert service.send(token, "30 min").revision == 1


def test_profile_writer_cannot_enter_after_final_read_before_publication(setup, monkeypatch):
    service, token, _, _ = setup
    first = service.send(token, "Até 30, no Norte")
    profile = service.store.read_profile(token)
    prefs = Preferences.model_validate(
        profile.model_dump(exclude={"version", "derived_weights"}) | {"max_total_cents": 0}
    )
    entered, checked = Event(), Event()
    publish = service._publish

    def pause(*args):
        entered.set()
        assert checked.wait(5)
        publish(*args)

    def update():
        gate = service.store.coordinate(token)
        acquired = gate.acquire(blocking=False)
        if acquired:
            gate.release()
        checked.set()
        assert not acquired
        service.store.replace_preferences(token, prefs)

    monkeypatch.setattr(service, "_publish", pause)
    with ThreadPoolExecutor() as pool:
        turn = pool.submit(reply, service, token, first, "30 min")
        assert entered.wait(5)
        mutation = pool.submit(update)
        response = turn.result(timeout=5)
        mutation.result(timeout=5)
    assert response.recommendation.profile_version == profile.version
    assert response.recommendation.effective_context.max_total_cents == 5000
    assert service.store.read_profile(token).max_total_cents == 0
    with pytest.raises(ConversationConflict, match="context changed"):
        reply(service, token, response, "R$ 50")


def test_protocol_oracle_enforces_filters_tie_break_and_distinct_restaurants(setup, monkeypatch):
    service, _, _, _ = setup
    catalog = generate_catalog(seed=43)
    reference = catalog.reference_at
    rows = (
        ("a", "r1", 3500, "yes", True, "demo-central", 20, 30),
        ("b", "r1", 3000, "yes", True, "demo-central", 20, 30),
        ("c", "r2", 3000, "yes", True, "demo-central", 20, 30),
        ("d", "r3", 3501, "yes", True, "demo-central", 20, 30),
        ("e", "r4", 3000, "unknown", True, "demo-central", 20, 30),
        ("f", "r5", 3000, "yes", True, "demo-central", 31, 30),
        ("g", "r6", 3000, "yes", True, "demo-central", 20, 0),
        ("h", "r7", 3000, "yes", True, "demo-north", 20, 30),
        ("i", "r8", 3000, "yes", False, "demo-central", 20, 30),
    )
    offers = []
    quotes = []
    for oid, rid, price, diet, available, area, eta, valid_minutes in rows:
        offers.append(
            MealOffer(
                id=oid,
                restaurant_id=rid,
                meal_name=oid,
                price_cents=price,
                vegetarian_status=diet,
                available=available,
            )
        )
        quotes.append(
            DeliveryQuote(
                offer_id=oid,
                area_id=area,
                fee_cents=500,
                eta_minutes=eta,
                updated_at=reference - timedelta(minutes=1),
                valid_until=reference + timedelta(minutes=valid_minutes),
            )
        )
    catalog = catalog.model_copy(
        update={
            "offers": tuple(offers),
            "quotes": tuple(quotes),
            "restaurants": tuple(
                Restaurant(id=f"r{i}", name=f"R{i}", categories=("italiana",)) for i in range(1, 9)
            ),
            "personas": (catalog.personas[1],),
        }
    )
    token = service.store.create(
        CatalogStore(service.store.database).import_catalog(catalog), "persona-02"
    ).token
    # Seed 761 gives b and c identical artificial counts, exercising the ID tie-break.
    popularity = generate_popularity(catalog, seed=761)
    assert popularity.counts[1].count == popularity.counts[2].count
    monkeypatch.setattr(
        service.recommendations.popularity,
        "load",
        lambda catalog: bind_popularity(catalog, popularity),
    )
    runs = []
    render = recommendations._render

    def record(run):
        runs.append(run)
        return render(run)

    monkeypatch.setattr(recommendations, "_render", record)
    response = service.send(token, "R$ 40, no Centro e 30 min")
    assert tuple(item.offer.id for item in runs[0].eligible.candidates) == ("a", "b", "c")
    assert tuple(item.candidate.offer.id for item in runs[0].rankings[0].items) == ("b", "c", "a")
    assert response.outcome.offer_ids == ("b", "c")
    empty = reply(service, token, response, "R$ 34,99")
    assert empty.outcome.status == "empty"
    assert empty.outcome.offer_ids == ()
    single = reply(service, token, empty, "R$ 40, no Norte")
    assert single.outcome.status == "ready"
    assert single.outcome.offer_ids == ("h",)
