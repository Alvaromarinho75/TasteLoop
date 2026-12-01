"""Strict recommendation contract and token-authorized offline orchestration."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tasteloop.catalog import Catalog, Identifier, Text, UTCDateTime, VegetarianStatus
from tasteloop.catalog_store import snapshot_id
from tasteloop.eligibility import (
    BoundedCents,
    BoundedMinutes,
    Constraints,
    EligibilityResult,
    eligible_catalog,
)
from tasteloop.personalization import bind_categories, rank_personalized
from tasteloop.popularity import PopularityRanking, rank_popularity, select_display
from tasteloop.popularity_fixture import Digest, load_popularity
from tasteloop.pricing import total_cents
from tasteloop.sessions import PreferenceProfile, Preferences, SessionStore

Nonnegative = Annotated[int, Field(strict=True, ge=0)]
Positive = Annotated[int, Field(strict=True, gt=0)]


class RecommendationRequest(Constraints):
    policy: Literal["A", "B", "compare"]


class ClosedResponse(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, revalidate_instances="always"
    )


class AppliedContext(Preferences):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, revalidate_instances="always"
    )


class RecommendationItem(ClosedResponse):
    position: Annotated[int, Field(strict=True, ge=1, le=3)]
    offer_id: Identifier
    restaurant_id: Identifier
    meal_name: Text
    restaurant_name: Text
    categories: Annotated[tuple[Text, ...], Field(min_length=1)]
    vegetarian_status: VegetarianStatus
    price_cents: BoundedCents
    fee_cents: BoundedCents
    total_cents: BoundedCents
    eta_minutes: BoundedMinutes
    valid_until: UTCDateTime
    reasons: Annotated[tuple[Text, ...], Field(min_length=1)]


class PolicyResult(ClosedResponse):
    requested_policy: Literal["A", "B"]
    applied_policy: Literal["A", "B"]
    policy_version: Text
    status: Literal["ready", "empty", "fallback"]
    fallback_reason: Literal["no_usable_preferences"] | None
    items: Annotated[tuple[RecommendationItem, ...], Field(max_length=3)]

    @model_validator(mode="after")
    def verify(self) -> Self:
        if tuple(i.position for i in self.items) != tuple(range(1, len(self.items) + 1)):
            raise ValueError("invalid display positions")
        for field in ("offer_id", "restaurant_id"):
            if len({getattr(i, field) for i in self.items}) != len(self.items):
                raise ValueError("duplicate displayed resource")
        if (self.status == "empty") != (not self.items):
            raise ValueError("invalid empty state")
        if self.status == "fallback":
            if (self.requested_policy, self.applied_policy, self.fallback_reason) != (
                "B",
                "A",
                "no_usable_preferences",
            ):
                raise ValueError("invalid fallback")
        elif self.requested_policy != self.applied_policy or self.fallback_reason is not None:
            raise ValueError("invalid applied policy")
        return self


class RecommendationResponse(ClosedResponse):
    protocol_version: Literal["phase3-v1"] = "phase3-v1"
    snapshot_id: Digest
    catalog_version: Literal["synthetic-v2"]
    profile_version: Positive
    reference_at: UTCDateTime
    effective_context: AppliedContext
    eligible_count: Nonnegative
    eligible_restaurant_count: Nonnegative
    popularity_fixture_version: Literal["synthetic-popularity-v1"]
    results: Annotated[tuple[PolicyResult, ...], Field(min_length=1, max_length=2)]

    @model_validator(mode="after")
    def verify(self) -> Self:
        policies = tuple(r.requested_policy for r in self.results)
        if policies not in (("A",), ("B",), ("A", "B")):
            raise ValueError("invalid policy results")
        if not 0 <= self.eligible_restaurant_count <= self.eligible_count:
            raise ValueError("invalid candidate counts")
        for result in self.results:
            if len(result.items) != min(3, self.eligible_restaurant_count):
                raise ValueError("incomplete display projection")
            for item in result.items:
                if item.total_cents != total_cents(item.price_cents, item.fee_cents):
                    raise ValueError("invalid total")
                if (
                    item.total_cents > self.effective_context.max_total_cents
                    or item.eta_minutes > self.effective_context.max_eta_minutes
                    or item.valid_until <= self.reference_at
                    or (
                        self.effective_context.vegetarian_required
                        and item.vegetarian_status != "yes"
                    )
                ):
                    raise ValueError("ineligible displayed item")
        return self


class InvalidRecommendation(ValueError):
    """Validated query references an area outside the authorized catalog."""


class PopularityFiles:
    def __init__(self, directory: Path | None = None):
        configured = os.environ.get("TASTELOOP_POPULARITY_DIR") if directory is None else None
        self.directory = Path(configured) if configured else directory
        if self.directory is not None and not self.directory.is_absolute():
            raise ValueError("popularity directory must be absolute")

    def load(self, catalog: Catalog):
        path = (
            self.directory / (snapshot_id(catalog) + ".json")
            if self.directory is not None
            else Path(__file__).resolve().parents[2] / "data/synthetic/popularity-seed-42.json"
        )
        return load_popularity(path, catalog)


@dataclass(frozen=True)
class RecommendationRun:
    eligible: EligibilityResult
    rankings: tuple[PopularityRanking, ...]


def _render(run: RecommendationRun) -> RecommendationResponse:
    eligible = run.eligible
    context = eligible.context
    expected = {c.offer.id: c for c in eligible.candidates}
    results = []
    for ranking in run.rankings:
        if ranking.context is not context:
            raise ValueError("ranking changed effective context")
        if len(ranking.items) != len(expected) or {
            i.candidate.offer.id for i in ranking.items
        } != set(expected):
            raise ValueError("ranking changed eligible candidates")
        if any(item.candidate is not expected[item.candidate.offer.id] for item in ranking.items):
            raise ValueError("ranking changed original candidate data")
        items = []
        for position, item in enumerate(select_display(ranking), 1):
            candidate = item.candidate
            if candidate is not expected.get(candidate.offer.id):
                raise ValueError("projection changed eligible candidate")
            if candidate.quote.area_id != context.area_id:
                raise ValueError("quote area mismatch")
            items.append(
                RecommendationItem(
                    position=position,
                    offer_id=candidate.offer.id,
                    restaurant_id=candidate.restaurant.id,
                    meal_name=candidate.offer.meal_name,
                    restaurant_name=candidate.restaurant.name,
                    categories=candidate.restaurant.categories,
                    vegetarian_status=candidate.offer.vegetarian_status,
                    price_cents=candidate.offer.price_cents,
                    fee_cents=candidate.quote.fee_cents,
                    total_cents=candidate.total_cents,
                    eta_minutes=candidate.quote.eta_minutes,
                    valid_until=candidate.quote.valid_until,
                    reasons=item.reasons,
                )
            )
        results.append(
            PolicyResult(
                requested_policy=getattr(ranking, "requested_policy", "A"),
                applied_policy=getattr(ranking, "applied_policy", "A"),
                policy_version=ranking.policy_version,
                status=getattr(ranking, "status", "ready" if ranking.items else "empty"),
                fallback_reason=getattr(ranking, "fallback_reason", None),
                items=tuple(items),
            )
        )
    return RecommendationResponse(
        snapshot_id=context.snapshot_id,
        catalog_version=context.catalog_version,
        profile_version=context.profile_version,
        reference_at=context.reference_at,
        effective_context=AppliedContext.model_validate(
            context.model_dump(
                include={
                    "area_id",
                    "max_total_cents",
                    "max_eta_minutes",
                    "vegetarian_required",
                    "preferred_categories",
                }
            )
        ),
        eligible_count=len(expected),
        eligible_restaurant_count=len({c.restaurant.id for c in eligible.candidates}),
        popularity_fixture_version=run.rankings[0].fixture_version,
        results=tuple(results),
    )


class RecommendationService:
    def __init__(self, store: SessionStore, popularity: PopularityFiles):
        self.store, self.popularity = store, popularity

    def recommend(
        self,
        token: str,
        request: RecommendationRequest,
        *,
        expected_view: tuple[Catalog, PreferenceProfile] | None = None,
    ) -> RecommendationResponse:
        request = RecommendationRequest.model_validate(request.model_dump(mode="python"))
        catalog, profile = self.store.read_catalog_profile(token)
        if expected_view is not None and (catalog, profile) != expected_view:
            raise ValueError("recommendation data changed before ranking")
        if request.area_id is not None and request.area_id not in {a.id for a in catalog.areas}:
            raise InvalidRecommendation("unknown area")
        constraints = Constraints.model_validate(request.model_dump(exclude={"policy"}))
        eligible = eligible_catalog(catalog, profile, constraints)
        popularity = self.popularity.load(catalog)
        rankings = []
        if request.policy in {"A", "compare"}:
            rankings.append(rank_popularity(eligible, popularity))
        if request.policy in {"B", "compare"}:
            rankings.append(rank_personalized(eligible, popularity, bind_categories(catalog)))
        response = _render(RecommendationRun(eligible, tuple(rankings)))
        # Reauthorize before returning. Expiry/revocation denies; profile/catalog
        # change aborts instead of mixing versions or rerunning with new context.
        if self.store.read_catalog_profile(token) != (catalog, profile):
            raise ValueError("recommendation data changed during request")
        return response
