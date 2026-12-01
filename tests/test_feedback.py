"""Exposure ownership, migrations and reproducible ranking effects."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

import pytest
from sqlalchemy import event, inspect, select

from tasteloop.catalog_schema import (
    V2_TABLES,
    V3_ADDITIONS,
    SchemaMismatch,
    exposed_offers,
    exposures,
    feedback_events,
    initialize_schema,
    migrate_schema,
    schema_version,
)
from tasteloop.catalog_store import CatalogStore
from tasteloop.conversations import (
    ConversationConflict,
    ConversationService,
    ConversationUnavailable,
)
from tasteloop.database import Database, DatabaseConfig
from tasteloop.feedback import (
    ExposureContextChanged,
    FeedbackConflict,
    FeedbackRequest,
    FeedbackService,
    FeedbackTargetUnavailable,
)
from tasteloop.fixtures import generate_catalog
from tasteloop.recommendations import PopularityFiles, RecommendationRequest, RecommendationService
from tasteloop.sessions import Preferences, SessionStore


@pytest.fixture
def demo(tmp_path, monkeypatch):
    monkeypatch.delenv("TASTELOOP_POPULARITY_DIR", raising=False)
    db = Database(DatabaseConfig(tmp_path / "feedback.sqlite3"))
    db.initialize_storage()
    initialize_schema(db)
    catalog = generate_catalog()
    snapshot = CatalogStore(db).import_catalog(catalog)
    clock = [datetime(2026, 11, 30, 23, tzinfo=UTC)]
    store = SessionStore(db, clock=lambda: clock[0])
    try:
        yield store, catalog, snapshot, clock
    finally:
        db.close()


def ids(result):
    return [item.offer_id for item in result.items]


def test_comparison_feedback_changes_b_once_across_connections_and_isolates_visitors(demo):
    store, _, snapshot, _ = demo
    token = store.create(snapshot, "persona-03").token
    other = store.create(snapshot, "persona-03").token
    recommend = RecommendationService(store, PopularityFiles()).recommend
    request = RecommendationRequest(policy="compare", area_id="demo-north", max_eta_minutes=30)
    before = recommend(token, request)
    feedback = FeedbackService(store)
    exposure = feedback.expose(token, before, source="form")
    first_profile = store.read_profile(token)
    other_profile = store.read_profile(other)
    offer = before.results[1].items[2]
    submit = FeedbackRequest(
        event_id="a" * 32,
        exposure_id=exposure,
        policy="B",
        offer_id=offer.offer_id,
        kind="like",
    )
    with pytest.raises(FeedbackTargetUnavailable):
        feedback.submit(other, submit)

    other_store = SessionStore(store.database, clock=store.clock)
    barrier = Barrier(2)

    def concurrent(service):
        barrier.wait(timeout=5)
        return service.submit(token, submit)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(concurrent, service) for service in (feedback, FeedbackService(other_store))
        ]
        receipts = [future.result(timeout=10) for future in futures]
    assert receipts[0] == receipts[1]
    assert receipts[0].applied and receipts[0].weight_delta == 1
    assert receipts[0].profile_version == first_profile.version + 1
    profile = store.read_profile(token)
    assert profile.derived_weights == {"brasileira": 1}
    assert profile.model_dump(exclude={"version", "derived_weights"}) == first_profile.model_dump(
        exclude={"version", "derived_weights"}
    )
    with pytest.raises(FeedbackConflict):
        feedback.submit(token, submit.model_copy(update={"kind": "dislike"}))
    after = recommend(token, request)
    assert after.results[0] == before.results[0]
    assert after.eligible_count == before.eligible_count
    assert after.effective_context == before.effective_context
    assert ids(before.results[1]) == ["offer-005", "offer-020", "offer-051"]
    assert ids(after.results[1]) == ["offer-005", "offer-051", "offer-022"]
    assert after.results[1].policy_version == "categories-feedback-b-v2"
    empty = recommend(token, RecommendationRequest(policy="B", max_total_cents=0))
    assert (empty.results[0].status, empty.results[0].policy_version) == (
        "empty",
        "categories-feedback-b-v2",
    )
    assert store.read_profile(other) == other_profile
    assert recommend(other, request).results == before.results
    with store.database.engine.begin() as connection:
        rows = (
            connection.execute(
                select(exposed_offers).where(exposed_offers.c.exposure_id == exposure)
            )
            .mappings()
            .all()
        )
        assert {(row["policy"], row["offer_id"], row["position"]) for row in rows} == {
            (result.requested_policy, item.offer_id, item.position)
            for result in before.results
            for item in result.items
        }
        assert len(connection.execute(select(feedback_events)).all()) == 1
    print(
        f"Fase 5: A={ids(before.results[0])}; B antes={ids(before.results[1])}; "
        f"pesos={profile.derived_weights}; B depois={ids(after.results[1])}"
    )


@pytest.mark.parametrize(
    ("kind", "weight"),
    [
        ("click", 0.1),
        ("simulated_choice", 0.8),
        ("like", 1.0),
        ("dislike", -1.0),
    ],
)
def test_policy_cap_spans_exposures_and_resets_at_utc_midnight(demo, kind, weight):
    store, _, snapshot, clock = demo
    token = store.create(snapshot, "persona-03").token
    recs = RecommendationService(store, PopularityFiles())
    response = recs.recommend(token, RecommendationRequest(policy="compare", area_id="demo-north"))
    a, b = response.results
    shared = next(item for item in a.items if item.offer_id in ids(b))
    feedback = FeedbackService(store)
    request = FeedbackRequest(
        event_id="a" * 32,
        exposure_id=feedback.expose(token, response, source="form"),
        policy="A",
        offer_id=shared.offer_id,
        kind=kind,
    )
    receipt = feedback.submit(token, request)
    assert receipt.applied and receipt.weight_delta == weight
    updated = recs.recommend(token, RecommendationRequest(policy="A", area_id="demo-north"))
    second = request.model_copy(
        update={
            "event_id": "b" * 32,
            "exposure_id": feedback.expose(token, updated, source="form"),
        }
    )
    limited = feedback.submit(token, second)
    assert not limited.applied and limited.profile_version == receipt.profile_version
    clock[0] += timedelta(hours=1)
    assert feedback.submit(token, second) == limited
    assert feedback.submit(token, second.model_copy(update={"event_id": "c" * 32})).applied
    assert store.read_profile(token).derived_weights == {
        category: 2 * weight for category in shared.categories
    }


def test_conversation_exposure_and_new_profile_conflict(demo):
    store, _, snapshot, _ = demo
    token = store.create(snapshot, "persona-03").token
    recs = RecommendationService(store, PopularityFiles())
    feedback = FeedbackService(store)
    chat = ConversationService(recs)
    shown = []

    def expose(response):
        shown.append(feedback.expose(token, response, source="conversation"))

    first = chat.send(token, "Até 30, no Norte", before_publish=expose)
    assert not shown
    next_turn = chat.send(
        token,
        "30 min",
        conversation_id=first.conversation_id,
        revision=first.revision,
        before_publish=expose,
    )
    request = RecommendationRequest(policy="B", area_id="demo-north", max_eta_minutes=30)
    assert next_turn.recommendation == recs.recommend(token, request)
    response = FeedbackRequest(
        event_id="d" * 32,
        exposure_id=shown[0],
        policy="B",
        offer_id=next_turn.outcome.offer_ids[0],
        kind="like",
    )
    with pytest.raises(FeedbackTargetUnavailable):
        feedback.submit(token, response.model_copy(update={"policy": "A"}))
    feedback.submit(token, response)
    with pytest.raises(ExposureContextChanged):
        feedback.expose(token, next_turn.recommendation, source="form")
    with pytest.raises(ConversationConflict, match="context changed"):
        chat.send(
            token, "30 min", conversation_id=first.conversation_id, revision=next_turn.revision
        )
    chat.reset(token, first.conversation_id, next_turn.revision)
    fresh = chat.send(token, "No Norte, 30 min", before_publish=expose)
    assert fresh.recommendation == recs.recommend(token, request)
    chat.delete_session(token)
    with store.database.engine.begin() as connection:
        for table in V3_ADDITIONS:
            assert connection.execute(select(table)).first() is None


def test_event_and_profile_rollback_together(demo):
    store, _, snapshot, _ = demo
    token = store.create(snapshot, "persona-03").token
    before = store.read_profile(token)
    recs = RecommendationService(store, PopularityFiles())
    response = recs.recommend(token, RecommendationRequest(policy="B", area_id="demo-north"))
    feedback = FeedbackService(store)
    request = FeedbackRequest(
        event_id="a" * 32,
        exposure_id=feedback.expose(token, response, source="form"),
        policy="B",
        offer_id=response.results[0].items[0].offer_id,
        kind="like",
    )

    def fail(_conn, _cursor, statement, _params, _ctx, _many):
        if statement.startswith("INSERT INTO feedback_events"):
            raise RuntimeError("injected commit failure")

    event.listen(store.database.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="injected"):
            feedback.submit(token, request)
    finally:
        event.remove(store.database.engine, "before_cursor_execute", fail)
    assert store.read_profile(token) == before
    assert feedback.submit(token, request).applied


def test_turn_expiring_during_ranking_does_not_create_exposure(demo, monkeypatch):
    store, _, snapshot, clock = demo
    token = store.create(snapshot, "persona-03").token
    recs = RecommendationService(store, PopularityFiles())
    chat = ConversationService(recs)
    feedback = FeedbackService(store)
    first = chat.send(token, "Até 30, no Norte")
    clock[0] += timedelta(minutes=14, seconds=59)
    load = recs.popularity.load

    def closing_window(catalog):
        clock[0] += timedelta(seconds=1)
        return load(catalog)

    monkeypatch.setattr(recs.popularity, "load", closing_window)
    with pytest.raises(ConversationUnavailable):
        chat.send(
            token,
            "30 min",
            conversation_id=first.conversation_id,
            revision=first.revision,
            before_publish=lambda data: feedback.expose(token, data, source="conversation"),
        )
    with store.database.engine.begin() as connection:
        assert connection.execute(select(exposures)).first() is None


def test_explicit_migration_of_populated_v2_and_reopen(demo):
    store, catalog, snapshot, _ = demo
    a = store.create(snapshot, "persona-01")
    b = store.create(snapshot, "persona-02")
    store.replace_preferences(
        a.token,
        Preferences(
            area_id="demo-north",
            max_total_cents=4001,
            max_eta_minutes=35,
            vegetarian_required=True,
            preferred_categories=("italiana",),
        ),
    )
    old_profiles = (store.read_profile(a.token), store.read_profile(b.token))
    with store.database.engine.begin() as connection:
        for table in reversed(V3_ADDITIONS):
            table.drop(connection)
        connection.execute(schema_version.update().values(version=2))
        assert set(inspect(connection).get_table_names()) == V2_TABLES
    store.database.close()
    reopened = Database(store.database.config)
    try:
        with pytest.raises(SchemaMismatch):
            initialize_schema(reopened)

        def fail(_conn, _cursor, statement, _params, _ctx, _many):
            if statement.lstrip().startswith("CREATE TABLE feedback_events"):
                raise RuntimeError("migration failure")

        event.listen(reopened.engine, "before_cursor_execute", fail)
        try:
            with pytest.raises(RuntimeError, match="migration failure"):
                migrate_schema(reopened)
        finally:
            event.remove(reopened.engine, "before_cursor_execute", fail)
        with reopened.engine.begin() as connection:
            assert set(inspect(connection).get_table_names()) == V2_TABLES
            assert connection.execute(select(schema_version.c.version)).scalar_one() == 2
        migrate_schema(reopened)
        migrate_schema(reopened)
    finally:
        reopened.close()
    final = Database(store.database.config)
    try:
        current = SessionStore(final, clock=store.clock)
        assert CatalogStore(final).load(snapshot) == catalog
        assert (current.authenticate(a.token), current.authenticate(b.token)) == (
            a.session,
            b.session,
        )
        assert (current.read_profile(a.token), current.read_profile(b.token)) == old_profiles
        with final.engine.begin() as connection:
            assert connection.execute(select(schema_version.c.version)).scalar_one() == 3
            assert connection.execute(select(exposures)).first() is None
    finally:
        final.close()
