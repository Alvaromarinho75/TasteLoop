"""Reference A: order common eligible candidates; never widen eligibility."""

from dataclasses import dataclass

from tasteloop.eligibility import EffectiveContext, EligibilityResult, EligibleOffer
from tasteloop.popularity_fixture import BoundPopularity, PopularityFixture

POLICY_VERSION = "popularity-a-v1"


@dataclass(frozen=True)
class RankedOffer:
    candidate: EligibleOffer
    synthetic_count: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class PopularityRanking:
    context: EffectiveContext
    fixture_version: str
    fixture_checksum: str
    items: tuple[RankedOffer, ...]
    policy_version: str = POLICY_VERSION


def rank_popularity(eligible: EligibilityResult, popularity: BoundPopularity) -> PopularityRanking:
    """Use only the server-owned result from common eligibility and bound data.

    No catalog argument, SQL, clock, profile updates, eligibility fallback or IO.
    Python objects are internal data, not authorization credentials for clients.
    """
    if not isinstance(eligible, EligibilityResult) or not isinstance(popularity, BoundPopularity):
        raise TypeError("common eligibility result and bound popularity are required")
    fixture = PopularityFixture.model_validate(popularity.fixture.model_dump(mode="python"))
    context = eligible.context
    if (fixture.snapshot_id, fixture.catalog_checksum) != (
        context.snapshot_id,
        context.catalog_checksum,
    ):
        raise ValueError("popularity fixture does not match eligible snapshot/content")
    if tuple(row.offer_id for row in fixture.counts) != popularity.catalog_offer_ids:
        raise ValueError("bound popularity coverage mismatch")
    counts = {row.offer_id: row.count for row in fixture.counts}
    ids = tuple(item.offer.id for item in eligible.candidates)
    if len(ids) != len(set(ids)) or any(offer_id not in counts for offer_id in ids):
        raise ValueError("duplicate candidate or missing popularity")
    ordered = sorted(
        eligible.candidates,
        key=lambda item: (-counts[item.offer.id], item.total_cents, item.offer.id),
    )
    ranked = []
    for candidate in ordered:
        count = counts[candidate.offer.id]
        reasons = (
            f"Popularidade sintética artificial: {count}; sem dados reais de usuários.",
            f"Total com entrega: {candidate.total_cents} centavos; "
            f"limite: {context.max_total_cents} centavos.",
            f"ETA estimada: {candidate.quote.eta_minutes} min; "
            f"limite: {context.max_eta_minutes} min.",
            f"Cotação da área {context.area_id}, válida na referência sintética "
            f"{context.reference_at.isoformat()}.",
        )
        if context.vegetarian_required:
            reasons += ("Exigência vegetariana atendida pelo status declarado yes.",)
        ranked.append(RankedOffer(candidate, count, reasons))
    return PopularityRanking(context, fixture.fixture_version, fixture.checksum, tuple(ranked))


def distinct_restaurants(ranking: PopularityRanking) -> tuple[RankedOffer, ...]:
    """Complete projection, independent of the display cutoff."""
    seen = set()
    selected = []
    for item in ranking.items:
        restaurant_id = item.candidate.restaurant.id
        if restaurant_id not in seen:
            seen.add(restaurant_id)
            selected.append(item)
    return tuple(selected)


def select_display(ranking: PopularityRanking) -> tuple[RankedOffer, ...]:
    return distinct_restaurants(ranking)[:3]
