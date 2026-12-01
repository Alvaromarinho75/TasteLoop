"""Frozen 6A restaurant-ranking protocol. Run against official data only in 6B."""

import argparse
import csv
import json
import re
import zipfile
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from itertools import combinations
from math import log2
from pathlib import Path
from statistics import mean

PROTOCOL = "tasteloop-6a-v1"
SOURCE = "https://archive.ics.uci.edu/static/public/232/restaurant+consumer+data.zip"
FILES = ("rating_final.csv", "geoplaces2.csv", "chefmozcuisine.csv")
REQUIRED_COLUMNS = {
    "rating_final.csv": {"userID", "placeID", "rating"},
    "geoplaces2.csv": {"placeID"},
    "chefmozcuisine.csv": {"placeID", "Rcuisine"},
}


@dataclass(frozen=True, order=True)
class Rating:
    user: str
    restaurant: str
    grade: int


@dataclass(frozen=True)
class Split:
    train: tuple[Rating, ...]
    test: tuple[Rating, ...]
    excluded_users: int


def make_split(rows: list[Rating], catalog: set[str]) -> tuple[Split, dict[str, int]]:
    grouped: dict[str, dict[str, set[int]]] = defaultdict(lambda: defaultdict(set))
    outside = 0
    for row in rows:
        if type(row.grade) is not int or row.grade not in (0, 1, 2):
            raise ValueError("Invalid rating")
        user_rows = grouped[row.user]
        if row.restaurant not in catalog:
            outside += 1
        else:
            user_rows[row.restaurant].add(row.grade)
    train, test = [], []
    excluded = conflicts = 0
    for user, grades in sorted(grouped.items()):
        conflicts += sum(len(values) > 1 for values in grades.values())
        valid = [
            Rating(user, restaurant, next(iter(values)))
            for restaurant, values in sorted(grades.items())
            if len(values) == 1
        ]
        if len(valid) < 5:
            excluded += 1
            continue
        order = sorted(
            valid,
            key=lambda row: (
                sha256(f"42\0{row.user}\0{row.restaurant}".encode()).digest(),
                row.restaurant,
            ),
        )
        count = (len(valid) + 2) // 5
        test.extend(order[:count])
        train.extend(order[count:])
    split = Split(tuple(sorted(train)), tuple(sorted(test)), excluded)
    validate_split(split)
    return split, {"outside_catalog_rows": outside, "conflicting_pairs": conflicts}


def validate_split(split: Split) -> None:
    if any(
        type(row.grade) is not int or row.grade not in (0, 1, 2)
        for row in (*split.train, *split.test)
    ):
        raise ValueError("Invalid rating in split")
    train = {(row.user, row.restaurant) for row in split.train}
    test = {(row.user, row.restaurant) for row in split.test}
    if len(train) != len(split.train) or len(test) != len(split.test) or train & test:
        raise ValueError("Duplicate or leaked user-restaurant pair")
    if not split.train or {u for u, _ in train} != {u for u, _ in test}:
        raise ValueError("Every included user needs train and test")
    sizes = Counter(u for u, _ in train)
    held_out = Counter(u for u, _ in test)
    if any(
        n + held_out[u] < 5 or (n + held_out[u] + 2) // 5 != held_out[u] for u, n in sizes.items()
    ):
        raise ValueError("Invalid per-user split size")


def rank_candidates(
    train: tuple[Rating, ...],
    tags: dict[str, frozenset[str]],
    user: str,
    positive: Counter,
    count: Counter,
) -> tuple[list[str], list[str]]:
    own = [row for row in train if row.user == user]
    seen = {row.restaurant for row in own}
    weights: dict[str, Fraction] = defaultdict(Fraction)
    for row in own:
        categories = tags[row.restaurant]
        for category in categories:
            weights[category] += Fraction(row.grade - 1, len(categories))

    def baseline(restaurant):
        return -positive[restaurant], -count[restaurant], restaurant

    def personalized(restaurant):
        categories = tags[restaurant]
        signal = (
            sum(weights.get(category, Fraction(0)) for category in categories) / len(categories)
            if categories
            else Fraction(0)
        )
        return -signal, *baseline(restaurant)

    candidates = tags.keys() - seen
    return sorted(candidates, key=baseline), sorted(candidates, key=personalized)


def measures(ranking: list[str], held_out: dict[str, int]) -> tuple[float | None, float | None]:
    if len(ranking) != len(set(ranking)) or not held_out.keys() <= set(ranking):
        raise ValueError("Ranking must contain unique candidates and all held-out restaurants")

    def dcg(grades):
        return sum((2**grade - 1) / log2(position + 2) for position, grade in enumerate(grades))

    top = ranking[:5]
    ideal = dcg(sorted(held_out.values(), reverse=True)[:5])
    positives = sum(grade == 2 for grade in held_out.values())
    ndcg = dcg(held_out.get(restaurant, 0) for restaurant in top) / ideal if ideal else None
    recall = (
        sum(held_out.get(restaurant) == 2 for restaurant in top) / positives if positives else None
    )
    return ndcg, recall


def diversity(top: list[str], tags: dict[str, frozenset[str]]) -> tuple[float | None, int]:
    distances = [
        1 - len(tags[a] & tags[b]) / len(tags[a] | tags[b])
        for a, b in combinations(top, 2)
        if tags[a] and tags[b]
    ]
    return (mean(distances) if distances else None), len(distances)


def evaluate(split: Split, tags: dict[str, frozenset[str]]) -> dict:
    validate_split(split)
    if any(row.restaurant not in tags for row in (*split.train, *split.test)):
        raise ValueError("Split contains a restaurant outside the catalog")
    positive = Counter(row.restaurant for row in split.train if row.grade == 2)
    count = Counter(row.restaurant for row in split.train)
    held_out: dict[str, dict[str, int]] = defaultdict(dict)
    for row in split.test:
        held_out[row.user][row.restaurant] = row.grade
    users = {}
    universe = set()
    served = {"A": set(), "B": set()}
    for index, (user, grades) in enumerate(sorted(held_out.items()), 1):
        a, b = rank_candidates(split.train, tags, user, positive, count)
        universe.update(a)
        result = {
            "candidate_count": len(a),
            "test_ratings": len(grades),
            "positives": sum(grade == 2 for grade in grades.values()),
        }
        for policy, ranking in zip(("A", "B"), (a, b), strict=True):
            ndcg, recall = measures(ranking, grades)
            varied, pairs = diversity(ranking[:5], tags)
            served[policy].update(ranking[:5])
            result[policy] = {
                "ndcg": ndcg,
                "recall": recall,
                "diversity": varied,
                "diversity_pairs": pairs,
                "observed_at_5": sum(restaurant in grades for restaurant in ranking[:5]),
            }
        users[index] = result
    aggregates = {}
    for policy in ("A", "B"):
        summary = {
            "coverage": len(served[policy]) / len(universe),
            "covered_restaurants": len(served[policy]),
            "observed_at_5": sum(row[policy]["observed_at_5"] for row in users.values()),
            "diversity_pairs": sum(row[policy]["diversity_pairs"] for row in users.values()),
        }
        for metric in ("ndcg", "recall", "diversity"):
            values = [
                row[policy][metric] for row in users.values() if row[policy][metric] is not None
            ]
            summary[metric] = mean(values) if values else None
            summary[f"{metric}_users"] = len(values)
        aggregates[policy] = summary
    return {
        "users": users,
        "aggregates": aggregates,
        "excluded_users": split.excluded_users,
        "candidate_universe": len(universe),
        "short_lists": sum(row["candidate_count"] < 5 for row in users.values()),
        "train_ratings": len(split.train),
        "test_ratings": len(split.test),
        "no_positives": len(users) - aggregates["A"]["recall_users"],
        "no_graded_relevance": len(users) - aggregates["A"]["ndcg_users"],
        "delta_b_minus_a": {
            metric: (
                aggregates["B"][metric] - aggregates["A"][metric]
                if aggregates["A"][metric] is not None and aggregates["B"][metric] is not None
                else None
            )
            for metric in ("ndcg", "recall")
        },
    }


def _identifier(value: str, pattern: str) -> str:
    value = value.strip()
    if re.fullmatch(pattern, value) is None:
        raise ValueError("Unexpected UCI identifier")
    return value


def load_uci(
    path: Path, approved_sha256: str
) -> tuple[list[Rating], dict[str, frozenset[str]], dict]:
    archive = path.read_bytes()
    if sha256(archive).hexdigest() != approved_sha256:
        raise ValueError("UCI archive SHA-256 does not match the approved manifest")
    with zipfile.ZipFile(BytesIO(archive)) as zf:
        rows = {}
        hashes = {}
        for name in FILES:
            members = [info for info in zf.infolist() if Path(info.filename).name == name]
            if len(members) != 1:
                raise ValueError(f"Expected exactly one {name}")
            hashes[name] = sha256(zf.read(members[0])).hexdigest()
            with TextIOWrapper(zf.open(members[0]), encoding="latin-1", newline="") as stream:
                reader = csv.DictReader(stream, strict=True)
                columns = reader.fieldnames or []
                if len(columns) != len(set(columns)) or not REQUIRED_COLUMNS[name] <= set(columns):
                    raise ValueError(f"Invalid UCI header: {name}")
                rows[name] = []
                for row in reader:
                    if None in row or None in row.values():
                        raise ValueError(f"Invalid UCI row width: {name}")
                    rows[name].append({key: row[key] for key in REQUIRED_COLUMNS[name]})
    tags = {_identifier(row["placeID"], r"[0-9]+"): set() for row in rows["geoplaces2.csv"]}
    for row in rows["chefmozcuisine.csv"]:
        restaurant = _identifier(row["placeID"], r"[0-9]+")
        tag = " ".join(row["Rcuisine"].split()).casefold()
        if restaurant in tags and tag not in ("", "?"):
            tags[restaurant].add(tag)
    ratings = []
    for row in rows["rating_final.csv"]:
        grade = row["rating"].strip()
        if grade not in ("0", "1", "2"):
            raise ValueError("Unexpected UCI grade")
        ratings.append(
            Rating(
                _identifier(row["userID"], r"U[0-9]+"),
                _identifier(row["placeID"], r"[0-9]+"),
                int(grade),
            )
        )
    return (
        ratings,
        {restaurant: frozenset(values) for restaurant, values in tags.items()},
        {
            "source": SOURCE,
            "doi": "10.24432/C5DP41",
            "license": "CC BY 4.0",
            "archive_sha256": approved_sha256,
            "files_sha256": hashes,
            "rating_rows": len(ratings),
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    rows, tags, manifest = load_uci(args.archive, args.sha256)
    split, counts = make_split(rows, set(tags))
    # Only the digest of the partition is public, never the raw user/restaurant pairs.
    fingerprint = sha256(json.dumps(asdict(split), sort_keys=True).encode()).hexdigest()
    print(
        json.dumps(
            {
                "protocol": PROTOCOL,
                "manifest": manifest | counts,
                "split_sha256": fingerprint,
                "result": evaluate(split, tags),
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    main()
