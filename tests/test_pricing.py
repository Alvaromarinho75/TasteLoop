"""Boundary and persisted-snapshot checks for money and quote-time rules."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.fixtures import generate_catalog
from tasteloop.pricing import MAX_CENTS, fits_budget, is_quote_current, total_cents, validate_cents

# Contract oracle: deliberately independent of pricing.MAX_CENTS.
SIGNED64_MAX = 9223372036854775807


def test_max_cents_matches_signed64_contract():
    assert MAX_CENTS == 9223372036854775807
    assert validate_cents(2**63 - 1) == 9223372036854775807


@pytest.mark.parametrize(
    "price,fee,expected",
    [
        (0, 0, 0),
        (3500, 500, 4000),
        (3500, 501, 4001),
        (SIGNED64_MAX, 0, SIGNED64_MAX),
        (0, SIGNED64_MAX, SIGNED64_MAX),
        (SIGNED64_MAX - 1, 1, SIGNED64_MAX),
        (2**53, 1, 2**53 + 1),
    ],
)
def test_exact_totals(price, fee, expected):
    result = total_cents(price, fee)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "total,budget,expected",
    [
        (4000, 4000, True),
        (4001, 4000, False),
        (4001, 4001, True),
        (4000, 3999, False),
        (0, 0, True),
        (1, 0, False),
        (SIGNED64_MAX, SIGNED64_MAX, True),
    ],
)
def test_inclusive_budget(total, budget, expected):
    assert fits_budget(total, budget) is expected


@pytest.mark.parametrize(
    "invalid", [True, False, 1.0, float("inf"), float("nan"), "100", None, Decimal("100")]
)
def test_rejects_money_types_without_coercion(invalid):
    for operation in (
        lambda: validate_cents(invalid),
        lambda: total_cents(invalid, 0),
        lambda: total_cents(0, invalid),
        lambda: fits_budget(invalid, 0),
        lambda: fits_budget(0, invalid),
    ):
        with pytest.raises(TypeError):
            operation()


@pytest.mark.parametrize("invalid", [-1, 2**63, 2**100])
def test_rejects_invalid_money_values_in_every_position(invalid):
    for operation in (
        lambda: validate_cents(invalid),
        lambda: total_cents(invalid, 0),
        lambda: total_cents(0, invalid),
        lambda: fits_budget(invalid, 0),
        lambda: fits_budget(0, invalid),
    ):
        with pytest.raises(ValueError, match="integer range"):
            operation()


@pytest.mark.parametrize("price,fee", [(2**63 - 1, 1), (1, 2**63 - 1)])
def test_signed64_sum_boundary_rejects_overflow(price, fee):
    assert validate_cents(price) == price
    assert validate_cents(fee) == fee
    with pytest.raises(ValueError, match="integer range"):
        total_cents(price, fee)


@given(st.integers(min_value=1, max_value=SIGNED64_MAX))
def test_sum_overflow_even_when_each_operand_is_valid(fee):
    with pytest.raises(ValueError, match="integer range"):
        total_cents(SIGNED64_MAX - fee + 1, fee)


def test_quote_validity_boundaries_and_no_mutation():
    catalog = generate_catalog()
    quote = catalog.quotes[0]
    before = quote.model_dump_json()
    assert not is_quote_current(quote, at=quote.updated_at - timedelta(microseconds=1))
    assert is_quote_current(quote, at=quote.updated_at)
    assert is_quote_current(quote, at=quote.valid_until - timedelta(microseconds=1))
    assert not is_quote_current(quote, at=quote.valid_until)
    assert not is_quote_current(quote, at=quote.valid_until + timedelta(microseconds=1))
    assert quote.model_dump_json() == before


@pytest.mark.parametrize(
    "invalid",
    [
        datetime(2026, 11, 4),
        datetime(2026, 11, 4, tzinfo=timezone(timedelta(hours=-3))),
        "2026-11-04T18:00:00Z",
        None,
        0,
    ],
)
def test_rejects_non_utc_or_non_datetime_comparison_inputs(invalid):
    quote = generate_catalog().quotes[0]
    expected = ValueError if isinstance(invalid, datetime) else TypeError
    with pytest.raises(expected):
        is_quote_current(quote, at=invalid)


@pytest.mark.parametrize("field", ["updated_at", "valid_until"])
def test_invalid_quote_timestamps_cannot_bypass_rules_via_model_copy(field):
    quote = generate_catalog().quotes[0]
    for invalid in (datetime(2026, 11, 4), "invalid"):
        malformed = quote.model_copy(update={field: invalid})
        with pytest.raises((TypeError, ValueError)):
            is_quote_current(malformed, at=quote.updated_at)


@pytest.mark.parametrize("field", ["updated_at", "valid_until"])
@pytest.mark.parametrize("offset_hours", [-3, 3])
def test_quote_fields_deliberately_reject_non_utc_offsets(field, offset_hours):
    quote = generate_catalog().quotes[0]
    shifted = getattr(quote, field).astimezone(timezone(timedelta(hours=offset_hours)))
    # The instant is unchanged, so native aware-datetime comparisons would succeed.
    assert shifted == getattr(quote, field)
    malformed = quote.model_copy(update={field: shifted})
    with pytest.raises(ValueError, match="timestamp must be timezone-aware UTC"):
        is_quote_current(malformed, at=quote.updated_at)


def test_invalid_quote_intervals_and_wrong_quote_type_are_rejected():
    quote = generate_catalog().quotes[0]
    for end in (quote.updated_at, quote.updated_at - timedelta(microseconds=1)):
        with pytest.raises(ValueError, match="after updated_at"):
            is_quote_current(quote.model_copy(update={"valid_until": end}), at=quote.updated_at)
    with pytest.raises(TypeError, match="DeliveryQuote"):
        is_quote_current(None, at=quote.updated_at)


@pytest.mark.parametrize(
    "reference_at",
    [
        datetime(1, 1, 1, 0, 10, tzinfo=UTC),
        datetime(2026, 11, 4, 18, 0, 0, 123456, tzinfo=UTC),
        datetime(9999, 12, 31, 23, 29, 59, 999999, tzinfo=UTC),
    ],
)
def test_rules_on_reopened_snapshots_preserve_types_and_boundaries(tmp_path, reference_at):
    catalog = generate_catalog(reference_at=reference_at)
    config = DatabaseConfig(tmp_path / "catalog.sqlite3")
    database = Database(config)
    try:
        database.initialize_storage()
        initialize_schema(database)
        identity = CatalogStore(database).import_catalog(catalog)
    finally:
        database.close()
    reopened = Database(config)
    try:
        recovered = CatalogStore(reopened).load(identity)
        assert recovered.model_dump_json() == catalog.model_dump_json()
        offers = {offer.id: offer for offer in recovered.offers}
        quotes = {(q.offer_id, q.area_id): q for q in recovered.quotes}
        for offer_id, expected in [("offer-001", 4000), ("offer-002", 4001)]:
            quote = quotes[offer_id, "demo-north"]
            cost = total_cents(offers[offer_id].price_cents, quote.fee_cents)
            assert cost == expected
            assert fits_budget(cost, 4000) is (expected == 4000)
            assert fits_budget(cost, 4001)
            assert is_quote_current(quote, at=recovered.reference_at)
        assert not is_quote_current(quotes["offer-004", "demo-north"], at=recovered.reference_at)
        assert not is_quote_current(quotes["offer-006", "demo-north"], at=recovered.reference_at)
        for quote in recovered.quotes:
            original = next(
                q
                for q in catalog.quotes
                if (q.offer_id, q.area_id) == (quote.offer_id, quote.area_id)
            )
            assert quote.updated_at == original.updated_at
            assert quote.valid_until == original.valid_until
            assert quote.updated_at.utcoffset() == timedelta(0)
            assert quote.valid_until.utcoffset() == timedelta(0)
    finally:
        reopened.close()
