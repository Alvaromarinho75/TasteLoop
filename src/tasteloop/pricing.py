"""Exact money and quote-time rules; no ranking, IO, or implicit clock."""

from datetime import datetime

from tasteloop.catalog import DeliveryQuote, require_utc

MAX_CENTS = 2**63 - 1


def validate_cents(value: int) -> int:
    """Accept only nonnegative built-in integers representable in SQLite."""
    if type(value) is not int:
        raise TypeError("money must be integer cents, without coercion")
    if not 0 <= value <= MAX_CENTS:
        raise ValueError("money is outside the SQLite nonnegative integer range")
    return value


def total_cents(price_cents: int, fee_cents: int) -> int:
    """Add meal and delivery, rejecting invalid operands and sum overflow."""
    price = validate_cents(price_cents)
    fee = validate_cents(fee_cents)
    return validate_cents(price + fee)


def fits_budget(total: int, max_total_cents: int) -> bool:
    """A valid total equal to the inclusive budget is affordable."""
    total = validate_cents(total)
    budget = validate_cents(max_total_cents)
    return total <= budget


def _utc(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError("quote comparison requires datetime values")
    return require_utc(value)


def is_quote_current(quote: DeliveryQuote, *, at: datetime) -> bool:
    """Check [updated_at, valid_until), using an explicit UTC instant.

    This checks only time validity, not area, availability, ETA or diet.
    Money operands and quotes must be selected from the same catalog snapshot
    by the caller; these scalar rules do not establish resource identity.
    """
    if not isinstance(quote, DeliveryQuote):
        raise TypeError("quote must be a DeliveryQuote")
    instant = _utc(at)
    updated_at = _utc(quote.updated_at)
    valid_until = _utc(quote.valid_until)
    if valid_until <= updated_at:
        raise ValueError("valid_until must be after updated_at")
    return updated_at <= instant < valid_until
