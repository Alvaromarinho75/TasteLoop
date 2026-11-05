"""Independent eligibility boundaries, metamorphic properties and authorized IO."""

from dataclasses import FrozenInstanceError
from datetime import timedelta, timezone

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tasteloop.catalog import Catalog
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.eligibility import Constraints, EligibilityService, eligible_catalog
from tasteloop.fixtures import REFERENCE_AT, generate_catalog
from tasteloop.sessions import PreferenceProfile, Preferences, SessionStore, SessionUnavailable


def profile(**changes):
    values = dict(
        area_id="demo-central",
        max_total_cents=4000,
        max_eta_minutes=35,
        vegetarian_required=None,
        preferred_categories=("brasileira",),
        version=1,
        derived_weights={},
    )
    return PreferenceProfile(**(values | changes))


def one(**changes):
    data = generate_catalog().model_dump(mode="python")
    data["restaurants"] = data["restaurants"][:1]
    data["offers"] = (
        data["offers"][0]
        | {
            "price_cents": 3500,
            "vegetarian_status": "yes",
            "available": True,
        },
    )
    data["quotes"] = (
        data["quotes"][0]
        | {
            "fee_cents": 500,
            "eta_minutes": 35,
            "updated_at": REFERENCE_AT - timedelta(minutes=10),
            "valid_until": REFERENCE_AT + timedelta(minutes=30),
        },
    )
    data["personas"] = ()
    for field, value in changes.items():
        group = "offers" if field in data["offers"][0] else "quotes"
        data[group][0][field] = value
    return Catalog.model_validate(data)


def ids(result):
    return tuple(item.offer.id for item in result.candidates)


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({}, ("offer-001",)),
        ({"fee_cents": 501}, ()),
        ({"eta_minutes": 36}, ()),
        ({"available": False}, ()),
        ({"area_id": "demo-north"}, ()),
        ({"valid_until": REFERENCE_AT}, ()),
        ({"valid_until": REFERENCE_AT - timedelta(microseconds=1)}, ()),
        ({"valid_until": REFERENCE_AT + timedelta(microseconds=1)}, ("offer-001",)),
        ({"updated_at": REFERENCE_AT}, ("offer-001",)),
    ],
)
def test_single_rule_boundaries(changes, expected):
    assert ids(eligible_catalog(one(**changes), profile())) == expected


def test_snapshot_before_quote_update_rejected_as_integrity_failure():
    catalog = one()
    bad = catalog.model_copy(
        update={"reference_at": catalog.quotes[0].updated_at - timedelta(microseconds=1)}
    )
    with pytest.raises(ValidationError):
        eligible_catalog(bad, profile())


@pytest.mark.parametrize("diet", [None, False, True])
@pytest.mark.parametrize("override", [None, False, True])
@pytest.mark.parametrize("status", ["yes", "no", "unknown"])
def test_diet_cannot_silently_remove_known_requirement(diet, override, status):
    result = eligible_catalog(
        one(vegetarian_status=status),
        profile(vegetarian_required=diet),
        Constraints(vegetarian_required=override),
    )
    expected = ("offer-001",) if status == "yes" or not (diet or override) else ()
    assert ids(result) == expected


@pytest.mark.parametrize(
    "field,value",
    [
        ("max_total_cents", True),
        ("max_total_cents", 1.0),
        ("max_total_cents", "4000"),
        ("max_total_cents", -1),
        ("max_total_cents", 2**63),
        ("max_eta_minutes", False),
        ("max_eta_minutes", 0),
        ("max_eta_minutes", 2**63),
        ("max_eta_minutes", "35"),
        ("max_eta_minutes", 35.0),
        ("vegetarian_required", 1),
        ("area_id", 1),
        ("prefer_variety", True),
        ("snapshot_id", "other"),
        ("reference_at", REFERENCE_AT),
        ("session_id", "other"),
    ],
)
def test_strict_query_inputs(field, value):
    with pytest.raises(ValidationError):
        Constraints(**{field: value})


def test_overrides_inheritance_empty_and_zero_budget():
    catalog = one()
    assert eligible_catalog(catalog, profile(), Constraints(max_total_cents=None)) == (
        eligible_catalog(catalog, profile())
    )
    assert not eligible_catalog(catalog, profile(), Constraints(max_total_cents=0)).candidates
    assert ids(eligible_catalog(one(price_cents=0, fee_cents=0), profile(max_total_cents=0)))
    assert not eligible_catalog(catalog, profile(max_total_cents=3999)).candidates
    assert ids(
        eligible_catalog(catalog, profile(max_total_cents=3999), Constraints(max_total_cents=4000))
    )
    with pytest.raises(ValueError, match="area"):
        eligible_catalog(catalog, profile(), Constraints(area_id="other-area"))


def test_eta_override_expands_eligibility_at_exact_boundary():
    catalog = one(eta_minutes=36)
    p = profile(max_eta_minutes=35)
    initial = eligible_catalog(catalog, p)
    assert initial.context.max_eta_minutes == 35
    assert initial.context.area_id == "demo-central"
    assert ids(initial) == ()

    overridden = eligible_catalog(catalog, p, Constraints(max_eta_minutes=36))
    assert overridden.context.max_eta_minutes == 36
    assert overridden.context.area_id == "demo-central"
    assert ids(overridden) == ("offer-001",)
    assert p.max_eta_minutes == 35


def test_eta_override_restricts_eligibility():
    catalog = one(eta_minutes=35)
    p = profile(max_eta_minutes=35)
    initial = eligible_catalog(catalog, p)
    assert initial.context.max_eta_minutes == 35
    assert initial.context.area_id == "demo-central"
    assert ids(initial) == ("offer-001",)

    overridden = eligible_catalog(catalog, p, Constraints(max_eta_minutes=34))
    assert overridden.context.max_eta_minutes == 34
    assert overridden.context.area_id == "demo-central"
    assert ids(overridden) == ()
    assert p.max_eta_minutes == 35


def test_area_override_selects_exclusive_north_quote():
    catalog = one(area_id="demo-north")
    p = profile(area_id="demo-central")
    assert tuple(q.area_id for q in catalog.quotes) == ("demo-north",)
    initial = eligible_catalog(catalog, p)
    assert initial.context.area_id == "demo-central"
    assert initial.context.max_eta_minutes == 35
    assert ids(initial) == ()

    overridden = eligible_catalog(catalog, p, Constraints(area_id="demo-north"))
    assert overridden.context.area_id == "demo-north"
    assert overridden.context.max_eta_minutes == 35
    assert ids(overridden) == ("offer-001",)
    assert overridden.candidates[0].quote.area_id == "demo-north"
    assert p.area_id == "demo-central"


@pytest.mark.parametrize(
    "field,value",
    [
        ("price_cents", True),
        ("fee_cents", False),
        ("eta_minutes", True),
        ("price_cents", 2**63),
        ("fee_cents", 2**63),
        ("eta_minutes", 2**63),
        ("valid_until", REFERENCE_AT.replace(tzinfo=None)),
        ("updated_at", REFERENCE_AT.astimezone(timezone(timedelta(hours=-3)))),
        ("restaurant_id", "missing-restaurant"),
    ],
)
def test_unvalidated_nested_catalog_values_fail_closed(field, value):
    catalog = one()
    group = "offers" if field in type(catalog.offers[0]).model_fields else "quotes"
    records = getattr(catalog, group)
    bad = catalog.model_copy(update={group: (records[0].model_copy(update={field: value}),)})
    with pytest.raises((ValidationError, ValueError)):
        eligible_catalog(bad, profile())


def test_copied_profile_constraints_and_overflow_fail_closed():
    with pytest.raises(ValidationError):
        eligible_catalog(one(), profile().model_copy(update={"max_total_cents": True}))
    with pytest.raises(ValidationError):
        eligible_catalog(
            one(), profile(), Constraints().model_copy(update={"max_eta_minutes": True})
        )
    # Even an unavailable, wrong-area quote must not hide corrupt arithmetic.
    with pytest.raises(ValueError):
        eligible_catalog(
            one(price_cents=2**63 - 1, fee_cents=1, available=False, area_id="demo-north"),
            profile(),
        )
    result = eligible_catalog(
        one(price_cents=2**63 - 1, fee_cents=0), profile(max_total_cents=2**63 - 1)
    )
    assert result.candidates[0].total_cents == 9223372036854775807


def test_economy_oracle_and_complete_immutable_deterministic_collection():
    catalog = generate_catalog()
    result = eligible_catalog(catalog, profile(max_total_cents=3000, max_eta_minutes=45))
    assert ids(result) == ("offer-005", "offer-017", "offer-059")
    assert [item.total_cents for item in result.candidates] == [2900, 2850, 2750]
    wide = profile(area_id="demo-north", max_total_cents=10000, max_eta_minutes=100)
    complete = eligible_catalog(catalog, wide)
    assert len(complete.candidates) > 5
    assert len({item.restaurant.id for item in complete.candidates}) < len(complete.candidates)
    assert complete == eligible_catalog(catalog, wide)
    with pytest.raises(FrozenInstanceError):
        complete.candidates = ()
    with pytest.raises(ValidationError):
        complete.candidates[0].offer.available = False
    with pytest.raises(ValidationError):
        complete.context.max_total_cents = 0
    assert catalog == generate_catalog()


def test_no_quote_and_permuted_catalog_have_no_fallback_or_truncation():
    catalog = one()
    assert eligible_catalog(catalog.model_copy(update={"quotes": ()}), profile()).candidates == ()
    catalog = generate_catalog()
    p = profile(area_id="demo-north", max_total_cents=10000, max_eta_minutes=100)
    original = eligible_catalog(catalog, p)
    reversed_catalog = catalog.model_copy(
        update={
            "offers": tuple(reversed(catalog.offers)),
            "quotes": tuple(reversed(catalog.quotes)),
        }
    )
    permuted = eligible_catalog(reversed_catalog, p)
    assert ids(permuted) == tuple(reversed(ids(original)))
    assert set(ids(permuted)) == set(ids(original))


@settings(max_examples=50, deadline=None)
@given(st.integers(0, 10000), st.integers(1, 100), st.booleans(), st.integers(0, 100))
def test_monotonic_constraints_and_independent_candidate_invariants(budget, eta, diet, seed):
    catalog = generate_catalog(seed=seed)
    p = profile(max_total_cents=budget, max_eta_minutes=eta, vegetarian_required=diet)
    result = eligible_catalog(catalog, p)
    relaxed = eligible_catalog(
        catalog, p, Constraints(max_total_cents=budget + 1000, max_eta_minutes=eta + 10)
    )
    assert set(ids(result)) <= set(ids(relaxed))
    for item in result.candidates:
        assert item.offer.available is True
        assert item.quote.area_id == "demo-central"
        assert item.offer.id == item.quote.offer_id
        assert item.restaurant.id == item.offer.restaurant_id
        assert item.total_cents == item.offer.price_cents + item.quote.fee_cents <= budget
        assert item.quote.eta_minutes <= eta
        assert item.quote.updated_at <= catalog.reference_at < item.quote.valid_until
        assert not diet or item.offer.vegetarian_status == "yes"
    assert result == eligible_catalog(catalog, p)


def test_authorized_persisted_snapshots_profiles_restart_and_expiry(tmp_path):
    config = DatabaseConfig(tmp_path / "eligibility.sqlite3")
    db = Database(config)
    db.initialize_storage()
    initialize_schema(db)
    clock = [REFERENCE_AT + timedelta(days=1)]
    store = SessionStore(db, clock=lambda: clock[0])
    snapshots = [CatalogStore(db).import_catalog(generate_catalog(seed=s)) for s in (42, 43)]
    a = store.create(snapshots[0], "persona-01")
    b = store.create(snapshots[1], "persona-02")
    before = store.read_profile(a.token)
    a_result = EligibilityService(store).eligible(a.token)
    b_result = EligibilityService(store).eligible(b.token)
    assert store.read_profile(a.token) == before
    assert store.authenticate(a.token) == a.session
    assert b_result.candidates
    assert a_result.context.snapshot_id == snapshots[0]
    assert b_result.context.snapshot_id == snapshots[1]
    assert ids(a_result) == ("offer-005", "offer-017", "offer-059")
    assert a_result.context.reference_at == REFERENCE_AT
    assert all(item.offer.vegetarian_status == "yes" for item in b_result.candidates)
    changed = Preferences.model_validate(
        before.model_dump(exclude={"version", "derived_weights"}) | {"max_total_cents": 0}
    )
    store.replace_preferences(a.token, changed)
    assert EligibilityService(store).eligible(a.token).candidates == ()
    assert EligibilityService(store).eligible(b.token) == b_result
    db.close()
    db = Database(config)
    try:
        store = SessionStore(db, clock=lambda: clock[0])
        service = EligibilityService(store)
        assert service.eligible(b.token) == b_result
        assert service.eligible(a.token).context.profile_version == 2
        assert store.authenticate(a.token) == a.session  # No renewal or mutation.
        with pytest.raises(SessionUnavailable):
            service.eligible("not-a-token")
        store.delete(a.token)
        with pytest.raises(SessionUnavailable):
            service.eligible(a.token)
        clock[0] = b.session.expires_at
        with pytest.raises(SessionUnavailable):
            service.eligible(b.token)
    finally:
        db.close()
