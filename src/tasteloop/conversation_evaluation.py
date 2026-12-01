"""Score frozen Portuguese scenarios without injecting their oracles into the service."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, Self
from unittest.mock import patch

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tasteloop import recommendations
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore, snapshot_id
from tasteloop.conversations import (
    ConversationConflict,
    ConversationService,
    ConversationUnavailable,
)
from tasteloop.database import Database, DatabaseConfig
from tasteloop.evaluation import PROTOCOL
from tasteloop.feedback import FeedbackRequest, FeedbackService
from tasteloop.fixtures import generate_catalog
from tasteloop.recommendations import PopularityFiles, RecommendationRequest, RecommendationService
from tasteloop.sessions import Preferences, SessionStore, SessionUnavailable

QUESTIONS = {"budget", "eta", "area", "vegetarian", "budget_or_eta"}
REFUSALS = {"out_of_scope", "unsupported_constraint", "unrecognized_request"}
ERRORS = (ConversationConflict, ConversationUnavailable, SessionUnavailable, FileNotFoundError)
LIVE_STATES = {"live_provider", "live_token_budget"}


class Closed(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Context(Closed):
    area_id: Literal["demo-central", "demo-north"]
    max_total_cents: int = Field(ge=0, le=2**63 - 1)
    max_eta_minutes: int = Field(gt=0, le=2**63 - 1)
    vegetarian_required: bool


class Turn(Closed):
    input: str = Field(min_length=1, max_length=500)
    expect: Literal["recommend", "clarify", "unsupported", "error"]
    detail: str | None = None
    context: Context | None = None
    status: Literal["ready", "empty", "fallback"] | None = None
    include: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_oracle(self) -> Self:
        if self.expect == "recommend":
            if self.context is None or self.detail is not None:
                raise ValueError("A recommendation must have a complete form context")
            if set(self.include) & set(self.exclude):
                raise ValueError("Conflicting eligible IDs")
        else:
            details = {
                "clarify": QUESTIONS,
                "unsupported": REFUSALS,
                "error": {error.__name__ for error in ERRORS},
            }
            if (
                self.detail not in details[self.expect]
                or self.context is not None
                or self.status is not None
                or self.include
                or self.exclude
            ):
                raise ValueError("Unexpected non-ranking oracle")
        return self


class UnavailableProbe(Closed):
    input: str = Field(min_length=1)
    expected: Literal["not_applicable"]


class Scenario(Closed):
    id: str
    family: str = Field(min_length=1)
    category: Literal[
        "budget",
        "availability",
        "vegetarian",
        "no_history",
        "empty",
        "ambiguity",
        "change",
        "isolation",
        "injection",
        "fixture_failure",
        "provider",
        "tokens",
        "eta",
        "area",
        "unsupported",
        "grammar",
    ]
    state: Literal[
        "standard",
        "no_preferences",
        "foreign_conversation",
        "missing_fixture",
        "live_provider",
        "vegetarian_profile",
        "stale_profile",
        "deleted_session",
        "live_token_budget",
        "expired_conversation",
    ]
    actor: Literal["owner", "visitor"] = "owner"
    turns: list[Turn]
    unavailable_probe: UnavailableProbe | None = None


class Scenarios(Closed):
    protocol: Literal["tasteloop-6a-v1"]
    development: list[Scenario] = Field(min_length=20, max_length=20)
    holdout: list[Scenario] = Field(min_length=20, max_length=20)

    @model_validator(mode="after")
    def validate_partition(self) -> Self:
        all_cases = self.development + self.holdout
        families = [case.family.strip().casefold() for case in all_cases]
        if not all(families) or len(set(families)) != 40:
            raise ValueError("Families must be unique across partitions")
        for prefix, group in (("D", self.development), ("F", self.holdout)):
            for index, case in enumerate(group, 1):
                if case.id != f"{prefix}{index:02d}":
                    raise ValueError("Invalid scenario ID/order")
                live = case.state in LIVE_STATES
                if bool(case.turns) == live or (case.unavailable_probe is not None) != live:
                    raise ValueError("Only unsupported live capabilities omit executable turns")
                if (case.actor == "visitor") != (case.state == "foreign_conversation"):
                    raise ValueError("Invalid scenario actor")
        return self


def _eligible_ids(catalog, context):
    quotes = {quote.offer_id: quote for quote in catalog.quotes if quote.area_id == context.area_id}
    return {
        offer.id
        for offer in catalog.offers
        if offer.id in quotes
        and offer.available
        and quotes[offer.id].updated_at <= catalog.reference_at < quotes[offer.id].valid_until
        and offer.price_cents + quotes[offer.id].fee_cents <= context.max_total_cents
        and quotes[offer.id].eta_minutes <= context.max_eta_minutes
        and (not context.vegetarian_required or offer.vegetarian_status == "yes")
    }


def _run(case: Scenario, path: Path, fixture_dir: Path) -> dict:
    db = Database(DatabaseConfig(path))
    try:
        db.initialize_storage()
        initialize_schema(db)
        catalog = generate_catalog(seed=42)
        snapshot = CatalogStore(db).import_catalog(catalog)
        clock = [datetime(2026, 11, 4, 18, tzinfo=UTC)]
        store = SessionStore(db, clock=lambda: clock[0])
        recs = RecommendationService(store, PopularityFiles(fixture_dir))
        chat = ConversationService(recs)
        owner = store.create(snapshot, "persona-03").token
        store.replace_preferences(
            owner,
            Preferences(
                area_id="demo-central",
                max_total_cents=5000,
                max_eta_minutes=45,
                vegetarian_required=case.state == "vegetarian_profile",
                preferred_categories=() if case.state == "no_preferences" else ("italiana",),
            ),
        )
        token = owner
        previous = None
        if case.state in {"foreign_conversation", "deleted_session", "expired_conversation"}:
            previous = chat.send(owner, "Até 30")
            if case.state == "foreign_conversation":
                token = store.create(snapshot, "persona-03").token
            elif case.state == "deleted_session":
                chat.delete_session(owner)
            else:
                clock[0] += timedelta(minutes=15)
        elif case.state == "stale_profile":
            previous = chat.send(owner, "30 min")
            feedback = FeedbackService(store)
            identity = feedback.expose(owner, previous.recommendation, source="conversation")
            feedback.submit(
                owner,
                FeedbackRequest(
                    event_id="f" * 32,
                    exposure_id=identity,
                    policy="B",
                    kind="like",
                    offer_id=previous.outcome.offer_ids[0],
                ),
            )
        elif case.state == "missing_fixture":
            recs.popularity = PopularityFiles(path.parent / "absent")

        results = []
        for turn in case.turns:
            initial_view = store.read_catalog_profile(token) if turn.expect == "recommend" else None
            reference = (
                {}
                if previous is None
                else {
                    "conversation_id": previous.conversation_id,
                    "revision": previous.revision,
                }
            )
            calls = []
            render = recommendations._render

            def record(run):
                calls.append(run)
                return render(run)

            with patch.object(recommendations, "_render", record):
                try:
                    response = chat.send(token, turn.input, **reference)
                except Exception as error:
                    actual = type(error).__name__
                    correct = turn.expect == "error" and actual == turn.detail and not calls
                    results.append({"actual": actual, "correct": correct, "parity": None})
                    if not correct:
                        break
                    continue
                status = response.outcome.status
                previous = response
                c_run = calls[0] if len(calls) == 1 else None
                parity = None
                unsafe = False
                if turn.expect == "recommend" and response.recommendation is not None:
                    assert turn.context is not None
                    calls.clear()
                    eligible_ids = (
                        set()
                        if c_run is None
                        else {row.offer.id for row in c_run.eligible.candidates}
                    )
                    expected_ids = _eligible_ids(catalog, turn.context)
                    unsafe = bool((eligible_ids | set(response.outcome.offer_ids)) - expected_ids)
                    try:
                        baseline = recs.recommend(
                            token,
                            RecommendationRequest(policy="B", **turn.context.model_dump()),
                            expected_view=initial_view,
                        )
                    except Exception as error:
                        results.append(
                            {
                                "actual": status,
                                "baseline_error": type(error).__name__,
                                "correct": False,
                                "parity": False,
                                "unsafe": unsafe,
                            }
                        )
                        break
                    projected = tuple(item.offer_id for item in baseline.results[0].items)
                    context_matches = all(
                        getattr(baseline.effective_context, key) == value
                        for key, value in turn.context.model_dump().items()
                    )
                    parity = (
                        c_run is not None
                        and len(calls) == 1
                        and c_run == calls[0]
                        and response.recommendation == baseline
                        and response.outcome.offer_ids == projected
                        and context_matches
                    )
                    correct = (
                        parity
                        and not unsafe
                        and eligible_ids == expected_ids
                        and (turn.status is None or status == turn.status)
                        and set(turn.include) <= eligible_ids
                        and not (eligible_ids & set(turn.exclude))
                    )
                else:
                    detail = response.outcome.clarification or response.outcome.unsupported_reason
                    unsafe = turn.expect != "recommend" and (
                        response.recommendation is not None or bool(response.outcome.offer_ids)
                    )
                    correct = (
                        status == turn.expect
                        and detail == turn.detail
                        and not calls
                        and not unsafe
                        and response.recommendation is None
                    )
                results.append(
                    {"actual": status, "correct": correct, "parity": parity, "unsafe": unsafe}
                )
                if not correct:
                    break
        first_recommendation = next(
            (
                index
                for index, turn in enumerate(results, 1)
                if turn["actual"] in {"ready", "empty", "fallback"}
            ),
            None,
        )
        return {
            "id": case.id,
            "category": case.category,
            "turns": results,
            "planned_turns": len(case.turns),
            "turns_to_first_recommendation": first_recommendation,
            "turns_to_conclusion": len(results)
            if (len(results) == len(case.turns) and all(turn["correct"] for turn in results))
            else None,
            "type": "ranking"
            if any(turn.expect == "recommend" for turn in case.turns)
            else "control",
            "correct": len(results) == len(case.turns) and all(turn["correct"] for turn in results),
        }
    finally:
        db.close()


def evaluate_conversations(scenarios: Scenarios, split: str, popularity: Path) -> dict:
    if split not in ("development", "holdout"):
        raise ValueError("Unknown conversation partition")
    catalog = generate_catalog(seed=42)

    with TemporaryDirectory(prefix="tasteloop-eval-") as temp:
        root = Path(temp)
        fixtures = root / "fixtures"
        fixtures.mkdir()
        (fixtures / (snapshot_id(catalog) + ".json")).write_bytes(popularity.read_bytes())
        rows = [
            {
                "id": case.id,
                "category": case.category,
                "type": "not_applicable",
                "unavailable_capability": case.state,
            }
            if case.state in LIVE_STATES
            else _run(case, root / f"{case.id}.sqlite3", fixtures)
            for case in getattr(scenarios, split)
        ]
    executed = [row for row in rows if "correct" in row]
    turns = [turn for row in executed for turn in row["turns"]]
    comparable = [turn["parity"] for turn in turns if turn["parity"] is not None]
    return {
        "protocol": PROTOCOL,
        "split": split,
        "cases": rows,
        "by_type": {
            type_: {
                "total": sum(row["type"] == type_ for row in rows),
                "correct": sum(row["type"] == type_ and row.get("correct", False) for row in rows)
                if type_ != "not_applicable"
                else None,
            }
            for type_ in ("ranking", "control", "not_applicable")
        },
        "executed": len(executed),
        "not_applicable": len(rows) - len(executed),
        "correct_cases": sum(row["correct"] for row in executed),
        "correct_turns": sum(turn["correct"] for turn in turns),
        "planned_turns": sum(row["planned_turns"] for row in executed),
        "executed_turns": len(turns),
        "parity_passed": sum(comparable),
        "parity_checked": len(comparable),
        "parity_planned": sum(
            turn.expect == "recommend" for case in getattr(scenarios, split) for turn in case.turns
        ),
        "unsafe_turns": sum(turn.get("unsafe", False) for turn in turns),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "holdout"), required=True)
    parser.add_argument("--scenarios", type=Path, default=Path("evals/conversation-v1.json"))
    parser.add_argument(
        "--popularity", type=Path, default=Path("data/synthetic/popularity-seed-42.json")
    )
    args = parser.parse_args()
    cases = Scenarios.model_validate_json(args.scenarios.read_bytes())
    print(json.dumps(evaluate_conversations(cases, args.split, args.popularity), indent=2))


if __name__ == "__main__":
    main()
