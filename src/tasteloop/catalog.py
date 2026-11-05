"""Validated synthetic catalog data; no persistence or eligibility decisions."""

from datetime import datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    model_validator,
)

Identifier = Annotated[str, Field(strict=True, pattern=r"^[a-z][a-z0-9-]*$")]
Text = Annotated[str, Field(strict=True, min_length=1, pattern=r"\S")]
Cents = Annotated[int, Field(strict=True, ge=0)]
Minutes = Annotated[int, Field(strict=True, gt=0)]
VegetarianStatus = Literal["yes", "no", "unknown"]


def require_utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be timezone-aware UTC")
    return value


UTCDateTime = Annotated[AwareDatetime, AfterValidator(require_utc)]


class CatalogRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Restaurant(CatalogRecord):
    id: Identifier
    name: Text
    categories: Annotated[tuple[Text, ...], Field(min_length=1)]


class MealOffer(CatalogRecord):
    id: Identifier
    restaurant_id: Identifier
    meal_name: Text
    price_cents: Cents
    vegetarian_status: VegetarianStatus
    available: StrictBool


class DeliveryQuote(CatalogRecord):
    # A quote is uniquely identified by (offer_id, area_id) within a snapshot.
    offer_id: Identifier
    area_id: Identifier
    fee_cents: Cents
    eta_minutes: Minutes
    updated_at: UTCDateTime
    valid_until: UTCDateTime

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.valid_until <= self.updated_at:
            raise ValueError("valid_until must be after updated_at")
        return self


class DemoArea(CatalogRecord):
    id: Identifier
    name: Text


class DemoPersona(CatalogRecord):
    """Fictional starting preferences, not users or mutable session profiles."""

    id: Identifier
    name: Text
    area_id: Identifier
    max_total_cents: Cents
    max_eta_minutes: Minutes
    vegetarian_required: StrictBool | None
    preferred_categories: tuple[Text, ...]


class Catalog(CatalogRecord):
    catalog_version: Literal["synthetic-v1"] = "synthetic-v1"
    seed: StrictInt
    reference_at: UTCDateTime
    restaurants: Annotated[tuple[Restaurant, ...], Field(min_length=1)]
    offers: Annotated[tuple[MealOffer, ...], Field(min_length=1)]
    quotes: tuple[DeliveryQuote, ...]
    areas: Annotated[tuple[DemoArea, ...], Field(min_length=1)]
    personas: tuple[DemoPersona, ...]

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        ids = [
            entity.id
            for group in (self.restaurants, self.offers, self.areas, self.personas)
            for entity in group
        ]
        if len(ids) != len(set(ids)):
            raise ValueError("entity IDs must be unique across the catalog")
        restaurants = {item.id for item in self.restaurants}
        offers = {item.id for item in self.offers}
        areas = {item.id for item in self.areas}
        if any(offer.restaurant_id not in restaurants for offer in self.offers):
            raise ValueError("offer references an unknown restaurant")
        if any(persona.area_id not in areas for persona in self.personas):
            raise ValueError("persona references an unknown area")
        keys = [(quote.offer_id, quote.area_id) for quote in self.quotes]
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate quote for offer and area")
        for quote in self.quotes:
            if quote.offer_id not in offers or quote.area_id not in areas:
                raise ValueError("quote references an unknown offer or area")
            if quote.updated_at > self.reference_at:
                raise ValueError("quote updated_at is after the snapshot reference time")
        return self
