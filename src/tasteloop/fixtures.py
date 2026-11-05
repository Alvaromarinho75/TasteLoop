"""Reproducible fictional snapshot: python -m tasteloop.fixtures --output FILE."""

import argparse
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import StrictInt, TypeAdapter

from tasteloop.catalog import (
    Catalog,
    DeliveryQuote,
    DemoArea,
    DemoPersona,
    MealOffer,
    Restaurant,
    UTCDateTime,
)

REFERENCE_AT = datetime(2026, 11, 4, 18, 0, tzinfo=UTC)
MIN_REFERENCE_AT = datetime.min.replace(tzinfo=UTC) + timedelta(minutes=10)
MAX_REFERENCE_AT = datetime.max.replace(tzinfo=UTC) - timedelta(minutes=30)
CATEGORIES = ("brasileira", "italiana", "japonesa", "indiana", "mexicana")


def generate_catalog(seed: int = 42, reference_at: datetime = REFERENCE_AT) -> Catalog:
    """Use a local PRNG and a fixed reference time, never the wall clock."""
    seed = TypeAdapter(StrictInt).validate_python(seed)
    reference_at = TypeAdapter(UTCDateTime).validate_python(reference_at)
    if not MIN_REFERENCE_AT <= reference_at <= MAX_REFERENCE_AT:
        raise ValueError(
            f"reference_at must be between {MIN_REFERENCE_AT.isoformat()} "
            f"and {MAX_REFERENCE_AT.isoformat()} (inclusive)"
        )
    rng = random.Random(seed)
    areas = (
        DemoArea(id="demo-central", name="Centro ficticio"),
        DemoArea(id="demo-north", name="Norte ficticio"),
    )
    personas = tuple(
        DemoPersona(
            id=f"persona-{i + 1:02d}",
            name=name,
            area_id=areas[i % 2].id,
            max_total_cents=budget,
            max_eta_minutes=eta,
            vegetarian_required=vegetarian,
            preferred_categories=(CATEGORIES[i],),
        )
        for i, (name, budget, eta, vegetarian) in enumerate(
            (
                ("Economia ficticia", 3000, 45, None),
                ("Vegetariana ficticia", 4000, 35, True),
                ("Rapidez ficticia", 5000, 25, False),
                ("Variedade ficticia", 6000, 60, None),
                ("Limite ficticio", 4000, 35, False),
            )
        )
    )
    restaurants = tuple(
        Restaurant(
            id=f"restaurant-{i + 1:03d}",
            name=f"Cozinha Ficticia {i + 1:02d}",
            categories=(CATEGORIES[i % len(CATEGORIES)],),
        )
        for i in range(30)
    )
    offers = []
    quotes = []
    # Explicit edge cases remain stable across seeds; other prices/ETAs vary.
    scenarios = (
        (3500, "yes", True, 500, 35, "fresh"),
        (3500, "no", True, 501, 36, "fresh"),
        (1800, "unknown", False, 0, 20, "fresh"),
        (2200, "yes", True, 300, 30, "expired"),
        (2500, "unknown", True, 400, 25, "fresh"),
        (2800, "no", True, 200, 35, "boundary"),
    )
    for i in range(60):
        price = rng.randrange(1500, 6001, 50)
        status = ("yes", "no", "unknown")[i % 3]
        available = i % 11 != 0
        fee = rng.randrange(0, 1001, 50)
        eta = rng.randint(20, 60)
        freshness = "expired" if i % 9 == 0 else "fresh"
        if i < len(scenarios):
            price, status, available, fee, eta, freshness = scenarios[i]
        offer = MealOffer(
            id=f"offer-{i + 1:03d}",
            restaurant_id=restaurants[i // 2].id,
            meal_name=f"Refeicao individual ficticia {i + 1:02d}",
            price_cents=price,
            vegetarian_status=status,
            available=available,
        )
        offers.append(offer)
        validity_minutes = {"fresh": 30, "expired": -1, "boundary": 0}[freshness]
        # Odd-numbered offers serve both areas; even-numbered ones only the north.
        for area in areas if i % 2 == 0 else areas[1:]:
            quotes.append(
                DeliveryQuote(
                    offer_id=offer.id,
                    area_id=area.id,
                    fee_cents=fee,
                    eta_minutes=eta,
                    updated_at=reference_at - timedelta(minutes=10),
                    valid_until=reference_at + timedelta(minutes=validity_minutes),
                )
            )
    return Catalog(
        seed=seed,
        reference_at=reference_at,
        restaurants=restaurants,
        offers=tuple(offers),
        quotes=tuple(quotes),
        areas=areas,
        personas=personas,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    catalog = generate_catalog(seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((catalog.model_dump_json(indent=2) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
