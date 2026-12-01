"""Independent numerical oracles and fair A/B on the same eligible result."""

import re
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tasteloop.catalog import Catalog
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.eligibility import Constraints, EligibilityService, eligible_catalog
from tasteloop.fixtures import generate_catalog
from tasteloop.personalization import (
    AFFINITY_WEIGHT,
    CONTEXT_WEIGHT,
    NOVELTY_WEIGHT,
    PersonalizedOffer,
    bind_categories,
    rank_personalized,
)
from tasteloop.popularity import distinct_restaurants, rank_popularity, select_display
from tasteloop.popularity_fixture import bind_popularity, generate_popularity
from tasteloop.sessions import PreferenceProfile, Preferences, SessionStore, SessionUnavailable


def profile(**changes):
    values = dict(
        area_id="demo-north",
        max_total_cents=4000,
        max_eta_minutes=40,
        vegetarian_required=None,
        preferred_categories=("italiana",),
        version=1,
        derived_weights={},
    )
    return PreferenceProfile(**(values | changes))


def small(
    categories=(("italiana",), ("japonesa",), ("italiana", "japonesa"), ("mexicana",)),
    prices=None,
    etas=None,
):
    data = generate_catalog().model_dump(mode="python")
    n = len(categories)
    prices = (2000,) * n if prices is None else prices
    etas = (20,) * n if etas is None else etas
    data["restaurants"] = tuple(
        r | {"categories": cats}
        for r, cats in zip(data["restaurants"][:n], categories, strict=True)
    )
    data["offers"] = tuple(
        o
        | {
            "restaurant_id": data["restaurants"][i]["id"],
            "price_cents": prices[i],
            "available": True,
            "vegetarian_status": "yes",
        }
        for i, o in enumerate(data["offers"][:n])
    )
    ids = {o["id"]: i for i, o in enumerate(data["offers"])}
    data["quotes"] = tuple(
        q
        | {
            "fee_cents": 0,
            "eta_minutes": etas[ids[q["offer_id"]]],
            "valid_until": data["reference_at"] + timedelta(minutes=30),
        }
        for q in data["quotes"]
        if q["offer_id"] in ids and q["area_id"] == "demo-north"
    )
    data["personas"] = ()
    return Catalog.model_validate(data)


def setup(catalog, p=None, *, seed=42, constraints=None):
    eligible = eligible_catalog(catalog, profile() if p is None else p, constraints)
    popularity = bind_popularity(catalog, generate_popularity(catalog, seed=seed))
    return eligible, popularity, bind_categories(catalog)


def ids(ranking):
    return tuple(item.candidate.offer.id for item in ranking.items)


def test_hand_calculated_components_and_unredistributed_weights():
    assert (AFFINITY_WEIGHT, CONTEXT_WEIGHT, NOVELTY_WEIGHT) == (0.70, 0.20, 0.10)
    eligible, popularity, vocabulary = setup(small())
    a = rank_popularity(eligible, popularity)
    b = rank_personalized(eligible, popularity, vocabulary)
    assert b.context is a.context is eligible.context
    assert b.status == "ready" and b.applied_policy == "B"
    assert b.policy_version == "categories-context-b-v1" and b.fallback_reason is None
    assert b.fixture_checksum == a.fixture_checksum
    expected = {
        "offer-001": (1.0, 0.8),
        "offer-002": (0.0, 0.1),
        "offer-003": (0.7071067811865475, 0.5949747468305832),
        "offer-004": (0.0, 0.1),
    }
    for item in b.items:
        assert isinstance(item, PersonalizedOffer)
        affinity, score = expected[item.candidate.offer.id]
        c = item.components
        assert c.affinity == pytest.approx(affinity)
        assert (c.price_slack, c.eta_slack, c.context, c.novelty) == (0.5, 0.5, 0.5, 0.0)
        assert c.score == pytest.approx(score)
        assert 0 <= c.score <= 0.9
    assert ids(b)[:2] == ("offer-001", "offer-003")
    assert set(ids(a)) == set(ids(b)) == {c.offer.id for c in eligible.candidates}


@pytest.mark.parametrize(
    "preferences,affinities,scores",
    [
        (
            ("italiana", "japonesa"),
            (0.7071067811865475, 0.7071067811865475, 1.0, 0.0),
            (0.5949747468305832, 0.5949747468305832, 0.8, 0.1),
        ),
        (
            ("italiana", "mexicana"),
            (0.7071067811865475, 0.0, 0.5, 0.7071067811865475),
            (0.5949747468305832, 0.1, 0.45, 0.5949747468305832),
        ),
    ],
)
def test_binary_cosine_multiple_categories(preferences, affinities, scores):
    args = setup(small(), profile(preferred_categories=preferences))
    b = rank_personalized(*args)
    by_id = {item.candidate.offer.id: item.components for item in b.items}
    for index, (affinity, score) in enumerate(zip(affinities, scores, strict=True), 1):
        assert by_id[f"offer-{index:03d}"].affinity == pytest.approx(affinity)
        assert by_id[f"offer-{index:03d}"].score == pytest.approx(score)


def test_preference_changes_b_but_not_eligible_candidates_or_a_order():
    catalog = small()
    results = []
    for category in ("italiana", "japonesa"):
        eligible, popularity, vocabulary = setup(catalog, profile(preferred_categories=(category,)))
        a = rank_popularity(eligible, popularity)
        b = rank_personalized(eligible, popularity, vocabulary)
        assert a.context is b.context is eligible.context
        assert set(ids(a)) == set(ids(b)) == {"offer-001", "offer-002", "offer-003", "offer-004"}
        for item in b.items:
            assert any(item.candidate is c for c in eligible.candidates)
        results.append((a, b))
    assert ids(results[0][0]) == ids(results[1][0])
    assert ids(results[0][1])[:2] == ("offer-001", "offer-003")
    assert ids(results[1][1])[:2] == ("offer-002", "offer-003")


@pytest.mark.parametrize("preferences", [(), ("desconhecida",), ("ITALIANA",)])
def test_no_usable_preference_falls_back_exactly_to_a(preferences):
    eligible, popularity, vocabulary = setup(small(), profile(preferred_categories=preferences))
    a = rank_popularity(eligible, popularity)
    b = rank_personalized(eligible, popularity, vocabulary)
    assert b.requested_policy == "B" and b.applied_policy == "A"
    assert b.status == "fallback" and b.fallback_reason == "no_usable_preferences"
    assert b.policy_version == a.policy_version
    assert b.items == a.items and b.context is a.context
    assert b.usable_categories == ()
    assert not any(isinstance(item, PersonalizedOffer) for item in b.items)


def test_duplicate_unknown_preferences_do_not_change_vectors():
    catalog = small()
    original = rank_personalized(*setup(catalog))
    mixed = rank_personalized(
        *setup(
            catalog,
            profile(
                preferred_categories=("italiana", "italiana", "desconhecida"),
                derived_weights={"desconhecida": 10000.0},
            ),
        )
    )
    assert mixed.items == original.items
    assert mixed.usable_categories == ("italiana",)


def test_known_preference_only_in_ineligible_restaurant_is_not_fallback():
    catalog = small()
    catalog = catalog.model_copy(
        update={
            "offers": catalog.offers[:3]
            + (catalog.offers[3].model_copy(update={"available": False}),)
        }
    )
    args = setup(catalog, profile(preferred_categories=("mexicana",)))
    b = rank_personalized(*args)
    assert b.status == "ready" and b.applied_policy == "B"
    assert set(ids(b)) == {"offer-001", "offer-002", "offer-003"}
    assert all(
        item.components.affinity == 0 and item.components.score == pytest.approx(0.1)
        for item in b.items
    )


@pytest.mark.parametrize(
    "kind,seed,prices,etas,expected",
    [
        ("popularity", 42, (2000, 2000), (20, 20), ("offer-002", "offer-001")),
        ("total", 1246, (2000, 1000), (20, 30), ("offer-002", "offer-001")),
        ("id", 1246, (2000, 2000), (20, 20), ("offer-001", "offer-002")),
    ],
)
def test_exact_score_ties_use_popularity_total_id(kind, seed, prices, etas, expected):
    catalog = small(categories=(("italiana",), ("italiana",)), prices=prices, etas=etas)
    eligible, popularity, vocabulary = setup(catalog, seed=seed)
    b = rank_personalized(eligible, popularity, vocabulary)
    assert all(item.components.score == pytest.approx(0.8) for item in b.items)
    assert b.items[0].components.score == b.items[1].components.score
    if kind != "popularity":
        assert tuple(item.synthetic_count for item in b.items) == (320, 320)
    else:
        assert tuple(item.synthetic_count for item in b.items) == (165, 120)
    assert ids(b) == expected
    assert (
        rank_personalized(
            replace(eligible, candidates=tuple(reversed(eligible.candidates))),
            popularity,
            vocabulary,
        )
        == b
    )


def test_close_scores_are_not_rounded_before_ordering():
    catalog = small(categories=(("italiana",), ("italiana",)), prices=(2000, 2001), etas=(20, 20))
    eligible, popularity, vocabulary = setup(catalog, profile(max_total_cents=1_000_000))
    ranking = rank_personalized(eligible, popularity, vocabulary)
    by_id = {item.candidate.offer.id: item for item in ranking.items}
    assert tuple(c.offer.id for c in eligible.candidates) == ("offer-001", "offer-002")
    assert (ranking.context.max_total_cents, ranking.context.max_eta_minutes) == (1_000_000, 40)
    assert (by_id["offer-001"].synthetic_count, by_id["offer-002"].synthetic_count) == (120, 165)
    first, second = by_id["offer-001"].components, by_id["offer-002"].components
    # Independent decimal oracles: exact scores 0.8498 and 0.8497999.
    assert first.score == pytest.approx(0.8498, rel=0, abs=1e-15)
    assert second.score == pytest.approx(0.8497999, rel=0, abs=1e-15)
    assert first.score > second.score
    assert ids(ranking) == ("offer-001", "offer-002")
    assert (
        rank_personalized(
            replace(eligible, candidates=tuple(reversed(eligible.candidates))),
            popularity,
            vocabulary,
        )
        == ranking
    )


def test_context_changes_order_when_affinity_is_equal():
    catalog = small(categories=(("italiana",), ("italiana",)), prices=(1000, 3000), etas=(10, 30))
    eligible, popularity, vocabulary = setup(catalog)
    ranking = rank_personalized(eligible, popularity, vocabulary)
    by_id = {item.candidate.offer.id: item for item in ranking.items}
    assert ranking.context is eligible.context
    assert (ranking.context.max_total_cents, ranking.context.max_eta_minutes) == (4000, 40)
    assert tuple(c.offer.id for c in eligible.candidates) == ("offer-001", "offer-002")
    assert set(ids(ranking)) == {"offer-001", "offer-002"}
    assert (by_id["offer-001"].synthetic_count, by_id["offer-002"].synthetic_count) == (120, 165)
    # Same affinity; independently known context values are 3/4 and 1/4.
    assert by_id["offer-001"].components.affinity == by_id["offer-002"].components.affinity == 1.0
    assert by_id["offer-001"].components.context == 0.75
    assert by_id["offer-002"].components.context == 0.25
    assert by_id["offer-001"].components.score == pytest.approx(0.85, rel=0, abs=1e-15)
    assert by_id["offer-002"].components.score == pytest.approx(0.75, rel=0, abs=1e-15)
    assert ids(ranking) == ("offer-001", "offer-002")
    for item in ranking.items:
        assert any(item.candidate is candidate for candidate in eligible.candidates)


def test_context_uses_effective_limits_and_is_independent_of_other_candidates():
    catalog = small()
    eligible, popularity, vocabulary = setup(
        catalog,
        profile(max_total_cents=2000, max_eta_minutes=20),
        constraints=Constraints(max_total_cents=4000, max_eta_minutes=40),
    )
    b = rank_personalized(eligible, popularity, vocabulary)
    assert (b.context.max_total_cents, b.context.max_eta_minutes) == (4000, 40)
    assert all(item.components.context == 0.5 for item in b.items)
    only_first = replace(eligible, candidates=(eligible.candidates[0],))
    solo = rank_personalized(only_first, popularity, vocabulary)
    assert solo.items == tuple(item for item in b.items if item.candidate.offer.id == "offer-001")
    tighter = rank_personalized(*setup(catalog, profile(max_total_cents=2000, max_eta_minutes=20)))
    assert all(item.components.context == 0.0 for item in tighter.items)
    assert next(
        item for item in tighter.items if item.candidate.offer.id == "offer-001"
    ).components.score == pytest.approx(0.7)


def test_zero_budget_is_defined_and_empty_is_not_preference_fallback():
    catalog = small(categories=(("italiana",),), prices=(0,))
    b = rank_personalized(*setup(catalog, profile(max_total_cents=0)))
    c = b.items[0].components
    assert b.context.max_total_cents == 0 and b.items[0].candidate.total_cents == 0
    assert (c.price_slack, c.eta_slack, c.context, c.novelty) == (1.0, 0.5, 0.75, 0.0)
    assert c.score == pytest.approx(0.85)
    for preferences in ((), ("italiana",)):
        empty = rank_personalized(
            *setup(small(), profile(max_total_cents=0, preferred_categories=preferences))
        )
        assert empty.status == "empty" and empty.items == ()
        assert empty.fallback_reason is None


def test_context_includes_delivery_fee_instead_of_item_price_only():
    catalog = small(categories=(("italiana",),), prices=(1500,))
    catalog = catalog.model_copy(
        update={"quotes": (catalog.quotes[0].model_copy(update={"fee_cents": 500}),)}
    )
    b = rank_personalized(*setup(catalog))
    item = b.items[0]
    assert (
        item.candidate.offer.price_cents,
        item.candidate.quote.fee_cents,
        item.candidate.total_cents,
    ) == (1500, 500, 2000)
    assert item.components.price_slack == 0.5
    assert item.components.context == 0.5
    assert item.components.score == pytest.approx(0.8)


def test_explanations_preserve_a_facts_and_match_independent_score_oracle():
    eligible, popularity, vocabulary = setup(small(), profile(vegetarian_required=True))
    a = rank_popularity(eligible, popularity)
    b = rank_personalized(eligible, popularity, vocabulary)
    original = {item.candidate.offer.id: item for item in a.items}
    item = next(item for item in b.items if item.candidate.offer.id == "offer-001")
    for current in b.items:
        base = original[current.candidate.offer.id]
        assert current.candidate is base.candidate
        assert current.synthetic_count == base.synthetic_count
        assert current.reasons[: len(base.reasons)] == base.reasons
    text = "\n".join(item.reasons)

    def fact(label):
        matches = re.findall(
            r"(?<![\w/])" + re.escape(label) + r"\s*:\s*([-+]?\d+(?:\.\d+)?(?:e[-+]?\d+)?)",
            text,
            flags=re.I,
        )
        assert len(matches) == 1
        return float(matches[0])

    assert fact("Afinidade por categorias declaradas") == 1.0
    assert fact("Adequação ao contexto") == 0.5
    assert fact("folga de preço") == 0.5
    assert fact("folga de ETA") == 0.5
    assert fact("novidade") == 0.0
    assert fact("Score heurístico, não probabilidade") == pytest.approx(0.8)
    assert re.findall(r"pesos afinidade/contexto/novidade:\s*([0-9./]+)", text) == ["0.7/0.2/0.1"]
    assert item.components.matched_categories == ("italiana",)
    assert "('italiana',)" in text
    with pytest.raises(FrozenInstanceError):
        item.components.score = 1
    with pytest.raises(FrozenInstanceError):
        b.items = ()


def test_full_ranking_and_restaurant_projection_work_for_b_and_fallback():
    catalog = generate_catalog()
    for preferences in (("italiana",), ()):
        args = setup(
            catalog,
            profile(max_total_cents=10000, max_eta_minutes=100, preferred_categories=preferences),
        )
        b = rank_personalized(*args)
        assert len(b.items) == len(args[0].candidates) > 5
        projection = distinct_restaurants(b)
        assert len(projection) > 5
        assert select_display(b) == projection[:3]
        assert len(select_display(b)) == 3
        rest_ids = [item.candidate.restaurant.id for item in projection]
        assert len(rest_ids) == len(set(rest_ids))
        for item in projection:
            assert item is next(
                r for r in b.items if r.candidate.restaurant.id == item.candidate.restaurant.id
            )
        assert b == rank_personalized(*args)


def test_mismatched_or_invalid_vocabulary_and_popularity_fail_even_on_fallback():
    catalog = small()
    other = generate_catalog(seed=43)
    for p in (profile(), profile(preferred_categories=()), profile(max_total_cents=0)):
        eligible, popularity, vocabulary = setup(catalog, p)
        with pytest.raises(ValueError, match="vocabulary"):
            rank_personalized(eligible, popularity, bind_categories(other))
        with pytest.raises(ValueError, match="snapshot"):
            rank_personalized(
                eligible, bind_popularity(other, generate_popularity(other)), vocabulary
            )
        missing = vocabulary.model_copy(update={"categories": ("italiana",)})
        if eligible.candidates:
            with pytest.raises(ValueError, match="categories"):
                rank_personalized(eligible, popularity, missing)
        with pytest.raises(TypeError):
            rank_personalized(eligible, popularity, None)
    bad = bind_categories(catalog).model_copy(update={"categories": (True,)})
    with pytest.warns(UserWarning, match="serializer warnings"):
        with pytest.raises(ValidationError):
            rank_personalized(*setup(catalog)[:2], bad)


@settings(max_examples=30, deadline=None)
@given(st.integers(0, 10000), st.integers(1, 100), st.booleans(), st.booleans())
def test_determinism_bounds_and_preservation_of_common_eligibility(budget, eta, diet, cold):
    catalog = generate_catalog()
    args = setup(
        catalog,
        profile(
            max_total_cents=budget,
            max_eta_minutes=eta,
            vegetarian_required=diet,
            preferred_categories=() if cold else ("italiana",),
        ),
    )
    eligible, popularity, _ = args
    a = rank_popularity(eligible, popularity)
    b = rank_personalized(*args)
    assert a.context is b.context is eligible.context
    assert set(ids(a)) == set(ids(b)) == {c.offer.id for c in eligible.candidates}
    for item in b.items:
        assert any(item.candidate is c for c in eligible.candidates)
        assert item.candidate.total_cents <= budget and item.candidate.quote.eta_minutes <= eta
        assert not diet or item.candidate.offer.vegetarian_status == "yes"
        if isinstance(item, PersonalizedOffer):
            c = item.components
            assert 0 <= c.affinity <= 1 and 0 <= c.context <= 1 and 0 <= c.score <= 0.9
            assert c.novelty == 0.0
    assert b == rank_personalized(*args)


def test_session_profile_change_is_explicit_and_does_not_change_a_or_other_session(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "b.sqlite3"))
    db.initialize_storage()
    try:
        initialize_schema(db)
        catalog = small()
        # Synthetic personas are only needed to bootstrap this integration.
        data = catalog.model_dump(mode="python")
        data["personas"] = (
            generate_catalog().personas[0].model_dump()
            | {
                "area_id": "demo-north",
                "max_total_cents": 4000,
                "max_eta_minutes": 40,
                "preferred_categories": ("italiana",),
            },
        )
        catalog = Catalog.model_validate(data)
        snapshot = CatalogStore(db).import_catalog(catalog)
        store = SessionStore(db, clock=lambda: catalog.reference_at)
        a, other = store.create(snapshot, "persona-01"), store.create(snapshot, "persona-01")
        service = EligibilityService(store)
        popularity = bind_popularity(catalog, generate_popularity(catalog))
        vocabulary = bind_categories(catalog)
        before = service.eligible(a.token)
        profile_before = store.read_profile(a.token)
        first = rank_personalized(before, popularity, vocabulary)
        assert store.read_profile(a.token) == profile_before
        preferences = Preferences.model_validate(
            profile_before.model_dump(exclude={"version", "derived_weights"})
            | {"preferred_categories": ("japonesa",)}
        )
        store.replace_preferences(a.token, preferences)
        after = service.eligible(a.token)
        second = rank_personalized(after, popularity, vocabulary)
        assert first.context.profile_version == 1 and second.context.profile_version == 2
        assert first.items[0].candidate.offer.id == "offer-001"
        assert second.items[0].candidate.offer.id == "offer-002"
        assert after.candidates == before.candidates
        assert rank_popularity(after, popularity).items == rank_popularity(before, popularity).items
        assert rank_personalized(service.eligible(other.token), popularity, vocabulary) == first
        assert store.authenticate(a.token) == a.session
        store.delete(a.token)
        with pytest.raises(SessionUnavailable):
            service.eligible(a.token)
    finally:
        db.close()
