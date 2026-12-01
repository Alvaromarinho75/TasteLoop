"""Heuristic B on common eligibility, optionally using derived profile weights."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite, sqrt
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tasteloop.catalog import Catalog, Text
from tasteloop.catalog_store import checksum, snapshot_id
from tasteloop.eligibility import EffectiveContext, EligibilityResult, EligibleOffer
from tasteloop.popularity import PopularityRanking, RankedOffer, rank_popularity
from tasteloop.popularity_fixture import BoundPopularity, Digest

POLICY_VERSION = "categories-context-b-v1"
FEEDBACK_POLICY_VERSION = "categories-feedback-b-v2"
AFFINITY_WEIGHT = 0.70
CONTEXT_WEIGHT = 0.20
NOVELTY_WEIGHT = 0.10


class CategoryVocabulary(BaseModel):
    """Server-prepared metadata from the whole snapshot, not only eligible items."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    snapshot_id: Digest
    catalog_checksum: Digest
    categories: tuple[Text, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def canonical(self) -> Self:
        if self.categories != tuple(sorted(set(self.categories))):
            raise ValueError("category vocabulary must be unique and sorted")
        return self


def bind_categories(catalog: Catalog) -> CategoryVocabulary:
    catalog = Catalog.model_validate(catalog.model_dump(mode="python"))
    return CategoryVocabulary(
        snapshot_id=snapshot_id(catalog),
        catalog_checksum=checksum(catalog),
        categories=tuple(sorted({c for r in catalog.restaurants for c in r.categories})),
    )


@dataclass(frozen=True)
class ScoreComponents:
    affinity: float
    price_slack: float
    eta_slack: float
    context: float
    novelty: float
    score: float
    matched_categories: tuple[str, ...]


@dataclass(frozen=True)
class PersonalizedOffer(RankedOffer):
    components: ScoreComponents


@dataclass(frozen=True)
class PersonalizedRanking(PopularityRanking):
    policy_version: str = POLICY_VERSION
    requested_policy: Literal["B"] = "B"
    applied_policy: Literal["A", "B"] = "B"
    status: Literal["ready", "empty", "fallback"] = "ready"
    fallback_reason: Literal["no_usable_preferences"] | None = None
    protocol_version: str = "phase3-v1"
    usable_categories: tuple[str, ...] = ()


def _components(
    candidate: EligibleOffer,
    context: EffectiveContext,
    preferred: frozenset[str],
    derived: dict[str, float],
) -> ScoreComponents:
    categories = frozenset(candidate.restaurant.categories)
    matched = tuple(sorted(categories & preferred))
    # Dot product / product of norms for binary category vectors.
    affinity = len(matched) / sqrt(len(categories) * len(preferred)) if preferred else 0.5
    if derived:
        signal = sum(derived.get(category, 0.0) for category in sorted(categories))
        affinity = min(1.0, max(0.0, affinity + signal / (2 * len(categories))))
    # Exact ratios before conversion; money itself remains integer cents.
    if context.max_total_cents == 0:
        if candidate.total_cents != 0:
            raise ValueError("zero budget requires zero eligible total")
        price_slack = Fraction(1)
    else:
        price_slack = Fraction(
            context.max_total_cents - candidate.total_cents, context.max_total_cents
        )
    eta_slack = Fraction(
        context.max_eta_minutes - candidate.quote.eta_minutes, context.max_eta_minutes
    )
    adequacy = float((price_slack + eta_slack) / 2)
    novelty = 0.0
    score = AFFINITY_WEIGHT * affinity + CONTEXT_WEIGHT * adequacy + NOVELTY_WEIGHT * novelty
    return ScoreComponents(
        affinity, float(price_slack), float(eta_slack), adequacy, novelty, score, matched
    )


def rank_personalized(
    eligible: EligibilityResult, popularity: BoundPopularity, vocabulary: CategoryVocabulary
) -> PersonalizedRanking:
    """Share the exact eligible context with A; rank only its candidate objects.

    Inputs are internal server data, not client credentials. No automatic paid
    fallback, inferred preference, normalization by candidate min/max or top-k.
    """
    base = rank_popularity(eligible, popularity)
    if not isinstance(vocabulary, CategoryVocabulary):
        raise TypeError("bound category vocabulary is required")
    vocabulary = CategoryVocabulary.model_validate(vocabulary.model_dump(mode="python"))
    if (vocabulary.snapshot_id, vocabulary.catalog_checksum) != (
        eligible.context.snapshot_id,
        eligible.context.catalog_checksum,
    ):
        raise ValueError("category vocabulary does not match eligible snapshot/content")
    known = frozenset(vocabulary.categories)
    if any(not set(item.candidate.restaurant.categories) <= known for item in base.items):
        raise ValueError("candidate categories are missing from snapshot vocabulary")
    preferred = frozenset(eligible.context.preferred_categories) & known
    derived = {
        category: value
        for category, value in eligible.context.derived_weights.items()
        if category in known and value and isfinite(value)
    }
    version = FEEDBACK_POLICY_VERSION if derived else POLICY_VERSION
    metadata = dict(
        context=base.context,
        fixture_version=base.fixture_version,
        fixture_checksum=base.fixture_checksum,
        usable_categories=tuple(sorted(preferred | derived.keys())),
    )
    if not base.items:
        return PersonalizedRanking(**metadata, items=(), status="empty", policy_version=version)
    if not preferred and not derived:
        return PersonalizedRanking(
            **metadata,
            items=base.items,
            applied_policy="A",
            policy_version=base.policy_version,
            status="fallback",
            fallback_reason="no_usable_preferences",
        )
    items = []
    for item in base.items:
        components = _components(item.candidate, base.context, preferred, derived)
        reasons = item.reasons + (
            f"Afinidade por categorias {'e feedback' if derived else 'declaradas'}: "
            f"{components.affinity}; "
            f"categorias em comum: {components.matched_categories!r}.",
            f"Adequação ao contexto: {components.context}; "
            f"folga de preço: {components.price_slack}; folga de ETA: {components.eta_slack}.",
            f"Score heurístico, não probabilidade: {components.score}; "
            f"pesos afinidade/contexto/novidade: "
            f"{AFFINITY_WEIGHT}/{CONTEXT_WEIGHT}/{NOVELTY_WEIGHT}; "
            "novidade: 0.0, sem redistribuição de peso.",
        )
        if derived:
            category_weights = tuple(
                (category, derived[category])
                for category in sorted(set(item.candidate.restaurant.categories) & derived.keys())
            )
            if category_weights:
                reasons += (f"Pesos derivados do seu feedback: {category_weights!r}.",)
        items.append(PersonalizedOffer(item.candidate, item.synthetic_count, reasons, components))
    items.sort(
        key=lambda item: (
            -item.components.score,
            -item.synthetic_count,
            item.candidate.total_cents,
            item.candidate.offer.id,
        )
    )
    return PersonalizedRanking(
        **metadata,
        items=tuple(items),
        policy_version=version,
    )
