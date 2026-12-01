"""Common deterministic eligibility, independent of ranking and HTTP."""

from dataclasses import dataclass
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from tasteloop.catalog import (
    Catalog,
    DeliveryQuote,
    Identifier,
    MealOffer,
    Restaurant,
    UTCDateTime,
)
from tasteloop.catalog_store import checksum, snapshot_id
from tasteloop.pricing import MAX_CENTS, fits_budget, is_quote_current, total_cents, validate_cents
from tasteloop.sessions import PreferenceProfile, Preferences, SessionStore

BoundedCents = Annotated[int, Field(strict=True, ge=0, le=MAX_CENTS)]
BoundedMinutes = Annotated[int, Field(strict=True, gt=0, le=MAX_CENTS)]


class Constraints(BaseModel):
    """Per-query overrides only. No identity, time, score or variety input."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    area_id: Identifier | None = None
    max_total_cents: BoundedCents | None = None
    max_eta_minutes: BoundedMinutes | None = None
    vegetarian_required: StrictBool | None = None


class EffectiveContext(Preferences):
    snapshot_id: str
    catalog_checksum: str
    catalog_version: str
    reference_at: UTCDateTime
    profile_version: Annotated[int, Field(strict=True, gt=0, le=MAX_CENTS)]
    derived_weights: dict[str, float] = Field(default_factory=dict)


@dataclass(frozen=True)
class EligibleOffer:
    offer: MealOffer
    restaurant: Restaurant
    quote: DeliveryQuote
    total_cents: int


@dataclass(frozen=True)
class EligibilityResult:
    context: EffectiveContext
    candidates: tuple[EligibleOffer, ...]


def eligible_catalog(
    catalog: Catalog,
    profile: PreferenceProfile,
    constraints: Constraints | None = None,
) -> EligibilityResult:
    """Pure core for server-owned data, not an authorization entry point.

    Reconstruct nested raw Python values to reject bypassed validation. Preserve
    catalog order, every eligible offer, and the same context for later policies.
    Integrity failures raise instead of returning a partial or relaxed result.
    """
    catalog = Catalog.model_validate(catalog.model_dump(mode="python"))
    profile = PreferenceProfile.model_validate(profile.model_dump(mode="python"))
    overrides = (
        Constraints()
        if constraints is None
        else Constraints.model_validate(constraints.model_dump(mode="python"))
    )
    values = profile.model_dump(exclude={"version", "derived_weights"})
    for field in ("area_id", "max_total_cents", "max_eta_minutes"):
        value = getattr(overrides, field)
        if value is not None:
            values[field] = value
    values["vegetarian_required"] = (
        profile.vegetarian_required is True or overrides.vegetarian_required is True
    )
    if values["area_id"] not in {area.id for area in catalog.areas}:
        raise ValueError("area does not belong to the session snapshot")
    context = EffectiveContext(
        **values,
        snapshot_id=snapshot_id(catalog),
        catalog_checksum=checksum(catalog),
        catalog_version=catalog.catalog_version,
        reference_at=catalog.reference_at,
        profile_version=profile.version,
        derived_weights=profile.derived_weights,
    )
    # Validate integrity before filtering, including non-selected records.
    for offer in catalog.offers:
        validate_cents(offer.price_cents)
    offers = {offer.id: offer for offer in catalog.offers}
    for quote in catalog.quotes:
        validate_cents(quote.fee_cents)
        total_cents(offers[quote.offer_id].price_cents, quote.fee_cents)
        if quote.eta_minutes > MAX_CENTS:
            raise ValueError("ETA exceeds SQLite integer range")
    restaurants = {restaurant.id: restaurant for restaurant in catalog.restaurants}
    quotes = {quote.offer_id: quote for quote in catalog.quotes if quote.area_id == context.area_id}
    candidates = []
    for offer in catalog.offers:
        quote = quotes.get(offer.id)
        if quote is None:
            continue
        total = total_cents(offer.price_cents, quote.fee_cents)
        if (
            offer.available
            and is_quote_current(quote, at=context.reference_at)
            and fits_budget(total, context.max_total_cents)
            and quote.eta_minutes <= context.max_eta_minutes
            and (not context.vegetarian_required or offer.vegetarian_status == "yes")
        ):
            candidates.append(EligibleOffer(offer, restaurants[offer.restaurant_id], quote, total))
    return EligibilityResult(context, tuple(candidates))


class EligibilityService:
    """Token-authorized read; no persistence changes or implicit fallback."""

    def __init__(self, sessions: SessionStore):
        self.sessions = sessions

    def eligible(self, token: str, constraints: Constraints | None = None) -> EligibilityResult:
        catalog, profile = self.sessions.read_catalog_profile(token)
        return eligible_catalog(catalog, profile, constraints)
