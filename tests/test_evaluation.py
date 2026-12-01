"""Independent small oracles. This module never evaluates the real dataset or holdout."""

import json
import zipfile
from hashlib import sha256
from math import log2
from pathlib import Path

import pytest
from pydantic import ValidationError

from tasteloop.conversation_evaluation import Scenarios, evaluate_conversations
from tasteloop.evaluation import Rating, Split, diversity, evaluate, load_uci, make_split, measures

ROOT = Path(__file__).resolve().parents[1]


def test_order_changes_ndcg_but_neither_list_loses_the_positive():
    ideal, recall = measures(["x", "y"], {"x": 2, "y": 1})
    reversed_score, reverse_recall = measures(["y", "x"], {"x": 2, "y": 1})
    assert ideal == 1
    assert recall == reverse_recall == 1
    assert reversed_score == pytest.approx((1 + 3 / log2(3)) / (3 + 1 / log2(3)))
    assert reversed_score < ideal


def test_no_grade_two_and_no_graded_relevance_are_distinct():
    assert measures(["x", "y"], {"x": 1}) == (1, None)
    assert measures(["x", "y"], {"x": 0}) == (None, None)
    # Recall denominator includes a positive at rank 6, even though it cannot be shown.
    assert measures(list("abcdef"), {"a": 2, "f": 2})[1] == 0.5
    assert diversity(["x", "y", "z"], {"x": {"a"}, "y": {"a", "b"}, "z": set()}) == (0.5, 1)


def sample():
    tags = {str(i): frozenset({"c" if i < 4 else "d"}) for i in range(7)}
    rows = [Rating(user, str(i), i % 3) for user in ("u", "v") for i in range(5)]
    return rows, tags


def test_split_is_stable_with_duplicates_and_discards_conflicting_pairs():
    rows, tags = sample()
    conflict = [Rating("w", str(i), 1) for i in range(5)] + [Rating("w", "1", 2)]
    expanded = [*rows, rows[0], *conflict, Rating("outside", "999", 0)]
    split, counts = make_split(expanded, set(tags))
    assert make_split(list(reversed(expanded)), set(tags)) == (split, counts)
    assert (len(split.train), len(split.test), split.excluded_users) == (8, 2, 2)
    assert counts == {"outside_catalog_rows": 1, "conflicting_pairs": 1}
    assert evaluate(split, tags)["short_lists"] == 2


def test_rejects_leaked_pair_even_when_rating_values_differ():
    rows, tags = sample()
    split, _ = make_split(rows, set(tags))
    leaked = split.train[0]
    tampered = Split(split.train, (Rating(leaked.user, leaked.restaurant, 2), *split.test), 0)
    with pytest.raises(ValueError, match="leaked"):
        evaluate(tampered, tags)


def test_fitting_uses_only_training_signals(monkeypatch):
    from tasteloop import evaluation

    rows, tags = sample()
    split, _ = make_split(rows, set(tags))
    observed = []
    actual = evaluation.rank_candidates

    def capture(train, tags, user, positive, count):
        assert train == split.train
        assert sum(count.values()) == len(split.train)
        assert sum(positive.values()) == sum(row.grade == 2 for row in split.train)
        a, b = actual(train, tags, user, positive, count)
        assert (
            set(a) == set(b) == tags.keys() - {row.restaurant for row in train if row.user == user}
        )
        observed.append((a, b))
        return a, b

    monkeypatch.setattr(evaluation, "rank_candidates", capture)
    evaluate(split, tags)
    first = observed[:]
    changed = tuple(Rating(row.user, row.restaurant, (row.grade + 1) % 3) for row in split.test)
    observe_again = evaluate(Split(split.train, changed, split.excluded_users), tags)
    assert observed[len(first) :] == first
    assert len(observe_again["users"]) == 2


def test_uci_ingestion_uses_manifest_and_only_named_columns(tmp_path):
    path = tmp_path / "artificial.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("rating_final.csv", "userID,placeID,rating,food_rating\nU1,01,2,0\n")
        archive.writestr("geoplaces2.csv", "placeID,latitude\n01,9999\n02,9999\n")
        archive.writestr("chefmozcuisine.csv", "placeID,Rcuisine\n01, Grill \n01,GRILL\n02,?\n")
        archive.writestr("userprofile.csv", "never read this column\n")
    with pytest.raises(ValueError, match="SHA-256"):
        load_uci(path, "0" * 64)
    rows, tags, manifest = load_uci(path, sha256(path.read_bytes()).hexdigest())
    assert rows == [Rating("U1", "01", 2)]
    assert tags == {"01": {"grill"}, "02": set()}
    assert set(manifest["files_sha256"]) == {
        "rating_final.csv",
        "geoplaces2.csv",
        "chefmozcuisine.csv",
    }


@pytest.mark.parametrize(
    ("ratings", "message"),
    [
        ("userID,placeID,rating,rating\nU1,01,0,2\n", "header"),
        ("userID,placeID,rating\nU1,01,2,0\n", "width"),
    ],
)
def test_uci_rejects_ambiguous_csv(tmp_path, ratings, message):
    path = tmp_path / "artificial.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("rating_final.csv", ratings)
        archive.writestr("geoplaces2.csv", "placeID\n01\n")
        archive.writestr("chefmozcuisine.csv", "placeID,Rcuisine\n01,Grill\n")
    with pytest.raises(ValueError, match=message):
        load_uci(path, sha256(path.read_bytes()).hexdigest())


def test_frozen_scenario_structure_and_no_cross_partition_family():
    data = json.loads((ROOT / "evals/conversation-v1.json").read_bytes())
    Scenarios.model_validate(data)
    data["holdout"][0]["family"] = data["development"][0]["family"].upper()
    with pytest.raises(ValidationError, match="Families"):
        Scenarios.model_validate(data)


def test_development_only_verifies_conversation_against_form():
    cases = Scenarios.model_validate_json((ROOT / "evals/conversation-v1.json").read_bytes())
    scores = evaluate_conversations(
        cases, "development", ROOT / "data/synthetic/popularity-seed-42.json"
    )
    failures = [row for row in scores["cases"] if not row.get("correct", True)]
    assert not failures
    assert scores["correct_cases"] == scores["executed"] == 19
    assert scores["not_applicable"] == 1
    assert scores["unsafe_turns"] == 0
    assert scores["parity_passed"] == scores["parity_planned"]
    assert scores["cases"][5]["turns_to_first_recommendation"] == 2
    denied = scores["cases"][7]
    assert denied["turns_to_first_recommendation"] is None
    assert denied["turns_to_conclusion"] == 1
    assert scores["by_type"]["not_applicable"] == {"total": 1, "correct": None}
