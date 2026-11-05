"""Offline integrity and reproducibility checks, including local CLI exports."""

import random
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from hashlib import sha256

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tasteloop.catalog import Catalog, DeliveryQuote, MealOffer
from tasteloop.fixtures import REFERENCE_AT, generate_catalog


@pytest.fixture
def catalog():
    return generate_catalog()


@given(
    seed=st.integers(min_value=-(2**32), max_value=2**32),
    day_offset=st.integers(min_value=-365, max_value=365),
)
@settings(max_examples=20, deadline=None)
def test_reproducible_across_seeds_and_reference_times(seed, day_offset):
    reference_at = REFERENCE_AT + timedelta(days=day_offset)
    state = random.getstate()
    first = generate_catalog(seed, reference_at)
    random.random()  # Global PRNG state must have no influence on the next run.
    second = generate_catalog(seed, reference_at)
    random.setstate(state)
    assert first.model_dump_json() == second.model_dump_json()
    assert Catalog.model_validate_json(first.model_dump_json()) == first
    assert first.reference_at == reference_at
    for quote in first.quotes:
        assert quote.updated_at <= reference_at
        assert quote.updated_at < quote.valid_until


def test_generation_preserves_global_random_state():
    state = random.getstate()
    generate_catalog()
    assert random.getstate() == state


def test_counts_identifiers_references_and_types(catalog):
    assert (
        len(catalog.restaurants),
        len(catalog.offers),
        len(catalog.quotes),
        len(catalog.personas),
        len(catalog.areas),
    ) == (30, 60, 90, 5, 2)
    ids = [
        entity.id
        for group in (catalog.restaurants, catalog.offers, catalog.personas, catalog.areas)
        for entity in group
    ]
    assert len(ids) == len(set(ids))
    restaurants = {item.id for item in catalog.restaurants}
    offers = {item.id for item in catalog.offers}
    areas = {item.id for item in catalog.areas}
    assert areas == {"demo-central", "demo-north"}
    assert Counter(offer.restaurant_id for offer in catalog.offers) == dict.fromkeys(restaurants, 2)
    assert all(persona.area_id in areas for persona in catalog.personas)
    keys = [(quote.offer_id, quote.area_id) for quote in catalog.quotes]
    assert len(keys) == len(set(keys))
    for quote in catalog.quotes:
        assert quote.offer_id in offers and quote.area_id in areas
        assert quote.updated_at.utcoffset() == quote.valid_until.utcoffset() == timedelta(0)
        assert quote.updated_at < quote.valid_until
        assert type(quote.eta_minutes) is int and quote.eta_minutes > 0
    money = (
        [offer.price_cents for offer in catalog.offers]
        + [quote.fee_cents for quote in catalog.quotes]
        + [persona.max_total_cents for persona in catalog.personas]
    )
    assert all(type(value) is int and value >= 0 for value in money)
    assert all(type(offer.available) is bool for offer in catalog.offers)
    assert {offer.vegetarian_status for offer in catalog.offers} == {"yes", "no", "unknown"}


@pytest.mark.parametrize(
    ("group", "field", "value"),
    [
        ("offers", "price_cents", -1),
        ("offers", "price_cents", 1.0),
        ("offers", "price_cents", True),
        ("offers", "price_cents", "100"),
        ("offers", "vegetarian_status", "maybe"),
        ("offers", "available", "false"),
        ("offers", "available", 1),
        ("offers", "restaurant_id", "missing"),
        ("offers", "meal_name", "   "),
        ("offers", "id", ""),
        ("offers", "unexpected", "value"),
        ("restaurants", "categories", []),
        ("restaurants", "name", ""),
        ("quotes", "offer_id", "missing"),
        ("quotes", "area_id", "missing"),
        ("quotes", "fee_cents", -1),
        ("quotes", "fee_cents", False),
        ("quotes", "fee_cents", 0.5),
        ("quotes", "eta_minutes", 0),
        ("quotes", "eta_minutes", -1),
        ("quotes", "eta_minutes", True),
        ("quotes", "eta_minutes", 2.5),
        ("quotes", "updated_at", datetime(2026, 11, 4)),
        ("quotes", "updated_at", datetime(2026, 11, 4, tzinfo=timezone(timedelta(hours=-3)))),
        ("quotes", "valid_until", datetime(2026, 11, 4)),
        ("quotes", "updated_at", REFERENCE_AT + timedelta(minutes=1)),
        ("quotes", "valid_until", REFERENCE_AT - timedelta(minutes=10)),
        ("quotes", "valid_until", REFERENCE_AT - timedelta(minutes=11)),
        ("personas", "area_id", "missing"),
        ("personas", "max_total_cents", -1),
    ],
)
def test_rejects_invalid_fields_and_references(catalog, group, field, value):
    data = catalog.model_dump(mode="json")
    data[group][0][field] = value
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)


@pytest.mark.parametrize("group", ["restaurants", "offers", "areas", "personas", "quotes"])
def test_rejects_duplicate_entities_or_quote_keys(catalog, group):
    data = catalog.model_dump(mode="json")
    data[group].append(data[group][0].copy())
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)


def test_rejects_missing_fields_cross_type_ids_and_naive_reference(catalog):
    data = catalog.model_dump(mode="json")
    del data["offers"][0]["available"]
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)
    data = catalog.model_dump(mode="json")
    data["personas"][0]["id"] = data["restaurants"][0]["id"]
    with pytest.raises(ValidationError):
        Catalog.model_validate(data)
    with pytest.raises(ValidationError):
        generate_catalog(reference_at=datetime(2026, 11, 4))
    with pytest.raises(ValidationError):
        generate_catalog(seed=True)


def test_valid_zero_money_and_positive_minimum_eta(catalog):
    offer = catalog.offers[0].model_dump()
    quote = catalog.quotes[0].model_dump()
    assert MealOffer(**(offer | {"price_cents": 0})).price_cents == 0
    assert DeliveryQuote(**(quote | {"fee_cents": 0, "eta_minutes": 1})).eta_minutes == 1


def test_seed_changes_values_but_preserves_ids(catalog):
    other = generate_catalog(seed=43)
    assert [offer.id for offer in other.offers] == [offer.id for offer in catalog.offers]
    assert [offer.price_cents for offer in other.offers] != [o.price_cents for o in catalog.offers]


def test_scenarios_for_future_eligibility(catalog):
    offers = {offer.id: offer for offer in catalog.offers}
    quotes = {(q.offer_id, q.area_id): q for q in catalog.quotes}
    boundary = quotes["offer-001", "demo-central"]
    above = quotes["offer-002", "demo-north"]
    assert offers["offer-001"].price_cents + boundary.fee_cents == 4000
    assert offers["offer-002"].price_cents <= 4000
    assert offers["offer-002"].price_cents + above.fee_cents == 4001
    assert boundary.eta_minutes == 35 and above.eta_minutes == 36
    assert not offers["offer-003"].available
    assert offers["offer-004"].available
    assert quotes["offer-004", "demo-north"].valid_until < catalog.reference_at
    assert quotes["offer-006", "demo-north"].valid_until == catalog.reference_at
    assert ("offer-002", "demo-central") not in quotes
    for status in ("yes", "no", "unknown"):
        assert any(
            offers[q.offer_id].available
            and offers[q.offer_id].vegetarian_status == status
            and q.valid_until > catalog.reference_at
            for q in catalog.quotes
        )


def test_cli_exports_identical_valid_json(tmp_path):
    # Exercise the actual entry point twice, including UTF-8 and LF serialization.
    import subprocess
    import sys

    outputs = [tmp_path / "first.json", tmp_path / "second.json"]
    for path in outputs:
        subprocess.run(
            [sys.executable, "-m", "tasteloop.fixtures", "--seed", "42", "--output", str(path)],
            check=True,
            capture_output=True,
            timeout=30,
        )
    assert outputs[0].read_bytes() == outputs[1].read_bytes()
    assert b"\r\n" not in outputs[0].read_bytes()
    assert Catalog.model_validate_json(outputs[0].read_bytes()) == generate_catalog()


@pytest.mark.parametrize(
    "reference_at",
    [datetime(1, 1, 1, 0, 10, tzinfo=UTC), datetime(9999, 12, 31, 23, 29, 59, 999999, tzinfo=UTC)],
)
def test_supported_time_boundaries(reference_at):
    catalog = generate_catalog(reference_at=reference_at)
    assert catalog.reference_at == reference_at
    assert min(q.updated_at for q in catalog.quotes) == reference_at - timedelta(minutes=10)
    assert max(q.valid_until for q in catalog.quotes) == reference_at + timedelta(minutes=30)


@pytest.mark.parametrize(
    "reference_at",
    [
        datetime.min.replace(tzinfo=UTC),
        datetime(1, 1, 1, 0, 9, 59, 999999, tzinfo=UTC),
        datetime(9999, 12, 31, 23, 30, tzinfo=UTC),
        datetime.max.replace(tzinfo=UTC),
    ],
)
def test_rejects_unsupported_time_before_arithmetic(reference_at):
    with pytest.raises(ValueError, match="reference_at must be between"):
        generate_catalog(reference_at=reference_at)


def test_economy_persona_has_choices_and_tighter_budget_is_empty(catalog):
    persona = next(p for p in catalog.personas if p.id == "persona-01")
    offers = {offer.id: offer for offer in catalog.offers}
    # Independent test oracle for the blueprint filters, not production eligibility code.
    candidates = {
        q.offer_id: offers[q.offer_id].price_cents + q.fee_cents
        for q in catalog.quotes
        if q.area_id == persona.area_id
        and offers[q.offer_id].available
        and q.updated_at <= catalog.reference_at < q.valid_until
        and q.eta_minutes <= persona.max_eta_minutes
        and (not persona.vegetarian_required or offers[q.offer_id].vegetarian_status == "yes")
        and offers[q.offer_id].price_cents + q.fee_cents <= persona.max_total_cents
    }
    assert persona.max_total_cents == 3000
    assert candidates == {"offer-005": 2900, "offer-017": 2850, "offer-059": 2750}
    assert len({offers[key].restaurant_id for key in candidates}) == 3
    assert not {key for key, total in candidates.items() if total <= 2500}


def test_default_snapshot_matches_historical_reference():
    catalog = generate_catalog(seed=42)
    assert catalog.catalog_version == "synthetic-v2"
    assert catalog.reference_at == datetime(2026, 11, 4, 18, tzinfo=UTC)
    exported = (catalog.model_dump_json(indent=2) + "\n").encode("utf-8")
    assert sha256(exported).hexdigest() == (
        "c88ee5a0e9dc5bc6558f3732b5f23a23953c1c2fb7c3290d839ff52918199b08"
    )
