"""Synthetic provenance, complete ordering, and preservation of common eligibility."""

import json
import re
import subprocess
import sys
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from tasteloop.catalog import Catalog
from tasteloop.catalog_schema import initialize_schema
from tasteloop.catalog_store import CatalogStore
from tasteloop.database import Database, DatabaseConfig
from tasteloop.eligibility import Constraints, EligibilityService, eligible_catalog
from tasteloop.fixtures import REFERENCE_AT, generate_catalog
from tasteloop.popularity import distinct_restaurants, rank_popularity, select_display
from tasteloop.popularity_fixture import (
    PopularityFixture,
    bind_popularity,
    generate_popularity,
    load_popularity,
)
from tasteloop.sessions import PreferenceProfile, SessionStore

BUNDLED = Path(__file__).resolve().parents[1] / "data/synthetic/popularity-seed-42.json"


def profile(**changes):
    values = dict(
        area_id="demo-north",
        max_total_cents=10000,
        max_eta_minutes=100,
        vegetarian_required=None,
        preferred_categories=(),
        version=1,
        derived_weights={},
    )
    return PreferenceProfile(**(values | changes))


def reseal(payload):
    """Independent canonical checksum oracle; does not repair generator/coverage."""
    payload.pop("checksum", None)
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return payload | {"checksum": sha256(raw.encode("ascii")).hexdigest()}


def tied_catalog(*, second_price=3500):
    data = generate_catalog().model_dump(mode="python")
    data["restaurants"] = data["restaurants"][:1]
    data["offers"] = tuple(
        offer | {"available": True, "price_cents": price}
        for offer, price in zip(data["offers"][:2], (3500, second_price), strict=True)
    )
    data["quotes"] = tuple(
        quote | {"fee_cents": 500, "eta_minutes": 35}
        for quote in data["quotes"]
        if quote["offer_id"] in {"offer-001", "offer-002"}
    )
    data["personas"] = ()
    return Catalog.model_validate(data)


def ranked_ids(ranking):
    return tuple(item.candidate.offer.id for item in ranking.items)


def test_bundled_fixture_is_reproducible_and_separate():
    catalog = generate_catalog()
    original = catalog.model_dump_json()
    fixture = generate_popularity(catalog)
    assert fixture == generate_popularity(catalog)
    assert fixture.origin == "artificial-counts-no-user-data"
    assert len(fixture.counts) == 60
    assert fixture.checksum == "7f91d263556b5f6b095a6a945890ce67cfbc0d116acd1e6e8e4af7286c5a6c28"
    assert BUNDLED.read_bytes() == (fixture.model_dump_json(indent=2) + "\n").encode("utf-8")
    assert load_popularity(BUNDLED, catalog) == bind_popularity(catalog, fixture)
    assert catalog.model_dump_json() == original
    other = generate_popularity(catalog, seed=43)
    assert other.counts != fixture.counts


@pytest.mark.parametrize("value", [True, False, -1, 1001, 1.0, "12", None])
def test_invalid_counts_rejected_without_coercion(value):
    payload = generate_popularity(generate_catalog()).model_dump(mode="python")
    payload["counts"][0]["count"] = value
    with pytest.raises(ValidationError):
        PopularityFixture.model_validate(reseal(payload))


@pytest.mark.parametrize(
    "change", ["checksum", "count", "generator", "origin", "extra", "bool-seed"]
)
def test_corrupt_metadata_and_unreproducible_counts_fail(change):
    payload = generate_popularity(generate_catalog()).model_dump(mode="python")
    if change == "checksum":
        payload["checksum"] = "0" * 64
    elif change == "count":
        payload["counts"][0]["count"] = (payload["counts"][0]["count"] + 1) % 1001
        payload = reseal(payload)  # A fresh checksum alone cannot repair wrong counts.
    else:
        field, value = {
            "generator": ("generator_version", "unknown"),
            "origin": ("origin", "real-users"),
            "extra": ("user_id", "forbidden"),
            "bool-seed": ("seed", True),
        }[change]
        payload[field] = value
        payload = reseal(payload)
    with pytest.raises(ValidationError):
        PopularityFixture.model_validate(payload)


@pytest.mark.parametrize("kind", ["missing", "duplicate", "reordered", "extra"])
def test_coverage_requires_all_offers_not_only_eligible(kind):
    catalog = generate_catalog()
    fixture = generate_popularity(catalog)
    payload = fixture.model_dump(mode="python")
    rows = list(payload["counts"])
    if kind == "missing":
        rows.pop()  # offer-060 need not be eligible to require a count.
    elif kind == "duplicate":
        rows.append(rows[-1])
    elif kind == "reordered":
        rows.reverse()
    else:
        seed = payload["seed"]
        raw = json.dumps(["sha256-counts-v1", seed, "offer-999"], separators=(",", ":"))
        count = int.from_bytes(sha256(raw.encode("ascii")).digest(), "big") % 1001
        rows.append({"offer_id": "offer-999", "count": count})
    payload["counts"] = rows
    with pytest.raises(ValueError):
        bind_popularity(catalog, PopularityFixture.model_validate(reseal(payload)))


def test_snapshot_and_content_mismatches_rejected_even_with_equal_offer_ids():
    first = generate_catalog()
    other = generate_catalog(seed=43)
    assert tuple(o.id for o in first.offers) == tuple(o.id for o in other.offers)
    fixture = generate_popularity(first)
    bound = bind_popularity(first, fixture)
    with pytest.raises(ValueError, match="snapshot"):
        bind_popularity(other, fixture)
    with pytest.raises(ValueError, match="snapshot"):
        rank_popularity(eligible_catalog(other, profile()), bound)
    data = first.model_dump(mode="python")
    data["offers"][0]["price_cents"] += 1
    changed = Catalog.model_validate(data)  # Same version/seed/reference identity.
    with pytest.raises(ValueError, match="snapshot/content"):
        bind_popularity(changed, fixture)
    with pytest.raises(ValueError, match="snapshot/content"):
        rank_popularity(eligible_catalog(changed, profile()), bound)


def test_absent_fixture_malformed_file_and_copied_invalid_rows_fail(tmp_path):
    catalog = generate_catalog()
    eligible = eligible_catalog(catalog, profile())
    with pytest.raises(FileNotFoundError):
        load_popularity(tmp_path / "missing.json", catalog)
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{", encoding="utf-8")
    with pytest.raises(ValidationError):
        load_popularity(malformed, catalog)
    with pytest.raises(TypeError):
        rank_popularity(eligible, None)
    bound = bind_popularity(catalog, generate_popularity(catalog))
    row = bound.fixture.counts[0].model_copy(update={"count": True})
    copied = bound.fixture.model_copy(update={"counts": (row,) + bound.fixture.counts[1:]})
    with pytest.raises(ValidationError):
        rank_popularity(eligible, replace(bound, fixture=copied))
    with pytest.raises(ValueError, match="coverage"):
        rank_popularity(eligible, replace(bound, catalog_offer_ids=()))
    with pytest.raises(TypeError):
        rank_popularity(eligible.candidates, bound)


@pytest.mark.parametrize(
    "price,expected",
    [
        (3400, ("offer-002", "offer-001")),
        (3500, ("offer-001", "offer-002")),
    ],
)
def test_equal_popularity_ties_use_total_then_stable_id(price, expected):
    catalog = tied_catalog(second_price=price)
    fixture = generate_popularity(catalog, seed=1246)
    assert tuple(row.count for row in fixture.counts) == (320, 320)
    eligible = eligible_catalog(catalog, profile())
    bound = bind_popularity(catalog, fixture)
    ranking = rank_popularity(eligible, bound)
    assert ranked_ids(ranking) == expected
    assert (
        rank_popularity(replace(eligible, candidates=tuple(reversed(eligible.candidates))), bound)
        == ranking
    )
    assert len(ranking.items) == 2
    assert len(select_display(ranking)) == 1  # Both offers belong to one restaurant.


def test_full_order_and_display_projection_preserve_candidate_objects_and_facts():
    catalog = generate_catalog()
    eligible = eligible_catalog(catalog, profile())
    bound = load_popularity(BUNDLED, catalog)
    ranking = rank_popularity(eligible, bound)
    assert ranking == rank_popularity(eligible, bound)
    assert ranking.context is eligible.context
    assert len(ranking.items) == len(eligible.candidates) > 5
    by_id = {item.offer.id: item for item in eligible.candidates}
    counts = {row.offer_id: row.count for row in bound.fixture.counts}
    assert set(ranked_ids(ranking)) == set(by_id)
    for item in ranking.items:
        candidate = item.candidate
        assert candidate is by_id[candidate.offer.id]
        assert item.synthetic_count == counts[candidate.offer.id]
        assert f"{candidate.total_cents} centavos" in item.reasons[1]
        assert f"{candidate.quote.eta_minutes} min" in item.reasons[2]
        assert "artificial" in item.reasons[0] and "sem dados reais" in item.reasons[0]
    assert [item.synthetic_count for item in ranking.items] == sorted(
        (item.synthetic_count for item in ranking.items), reverse=True
    )
    projected = distinct_restaurants(ranking)
    display = select_display(ranking)
    assert len(projected) >= 5 and len(display) == 3
    assert display == projected[:3]
    restaurant_ids = tuple(item.candidate.restaurant.id for item in projected)
    assert len(restaurant_ids) == len(set(restaurant_ids))
    for item in projected:
        first = next(
            r for r in ranking.items if r.candidate.restaurant.id == item.candidate.restaurant.id
        )
        assert item is first
    assert ranking == rank_popularity(eligible, bound)  # Selection does not modify full ranking.
    with pytest.raises(FrozenInstanceError):
        ranking.items = ()
    with pytest.raises(FrozenInstanceError):
        ranking.items[0].synthetic_count = 1


@pytest.mark.parametrize("vegetarian_required", [False, True])
def test_reason_facts_match_independent_fixture_and_effective_constraints(vegetarian_required):
    catalog = tied_catalog()
    p = profile(
        area_id="demo-central",
        max_total_cents=3999,
        max_eta_minutes=34,
        vegetarian_required=vegetarian_required,
    )
    eligible = eligible_catalog(
        catalog,
        p,
        Constraints(
            area_id="demo-north",
            max_total_cents=4300,
            max_eta_minutes=36,
        ),
    )
    assert (
        eligible.context.area_id,
        eligible.context.max_total_cents,
        eligible.context.max_eta_minutes,
    ) == ("demo-north", 4300, 36)
    assert eligible.context.reference_at == datetime(2026, 11, 4, 18, tzinfo=UTC)
    fixture_counts = {
        row["offer_id"]: row["count"] for row in json.loads(BUNDLED.read_bytes())["counts"]
    }
    # Known artifact values, not computed by the reason renderer or its generator.
    assert (fixture_counts["offer-001"], fixture_counts["offer-002"]) == (120, 165)
    ranking = rank_popularity(eligible, bind_popularity(catalog, generate_popularity(catalog)))
    assert ranked_ids(ranking) == (
        ("offer-001",) if vegetarian_required else ("offer-002", "offer-001")
    )

    def number(pattern, text):
        matches = re.findall(pattern, text, flags=re.IGNORECASE)
        assert len(matches) == 1, (pattern, text)
        return int(matches[0])

    for item in ranking.items:
        # Parse semantic labels/units, not whole sentences or tuple positions.
        text = "\n".join(item.reasons)
        money = next(reason for reason in item.reasons if re.search(r"\btotal\b", reason, re.I))
        eta = next(reason for reason in item.reasons if re.search(r"\bETA\b", reason, re.I))
        assert (
            number(r"\bpopularidade\b[^:\n]*:\s*(\d+)\b", text)
            == (fixture_counts[item.candidate.offer.id])
            == item.synthetic_count
        )
        assert number(r"\btotal\b[^:\n]*:\s*(\d+)\s*centavos\b", money) == 4000
        assert number(r"\blimite\b[^:\n]*:\s*(\d+)\s*centavos\b", money) == 4300
        assert number(r"\bETA\b[^:\n]*:\s*(\d+)\s*min\b", eta) == 35
        assert number(r"\blimite\b[^:\n]*:\s*(\d+)\s*min\b", eta) == 36
        assert re.findall(r"\bdemo-[a-z0-9-]+\b", text) == ["demo-north"]
        timestamps = re.findall(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?",
            text,
        )
        assert len(timestamps) == 1
        reported_at = datetime.fromisoformat(timestamps[0])
        assert reported_at.utcoffset() == timedelta(0)
        assert reported_at == datetime(2026, 11, 4, 18, tzinfo=UTC)
        dietary = [
            reason for reason in item.reasons if re.search(r"\bvegetarian\w*\b", reason, re.I)
        ]
        assert bool(dietary) is vegetarian_required
        if vegetarian_required:
            assert len(dietary) == 1
            assert re.findall(r"\b(?:yes|no|unknown)\b", dietary[0]) == ["yes"]
            assert item.candidate.offer.vegetarian_status == "yes"


def test_valid_zero_counts_and_empty_candidates_have_no_fallback():
    catalog = tied_catalog()
    # Independent search for a legitimate zero; no missing-value imputation.
    for seed in range(20000):
        raw = json.dumps(["sha256-counts-v1", seed, "offer-001"], separators=(",", ":"))
        if int.from_bytes(sha256(raw.encode("ascii")).digest(), "big") % 1001 == 0:
            break
    else:
        pytest.fail("no zero seed")
    bound = bind_popularity(catalog, generate_popularity(catalog, seed=seed))
    ranking = rank_popularity(eligible_catalog(catalog, profile()), bound)
    assert (
        next(
            item for item in ranking.items if item.candidate.offer.id == "offer-001"
        ).synthetic_count
        == 0
    )
    empty = eligible_catalog(catalog, profile(max_total_cents=0))
    ranked = rank_popularity(empty, bound)
    assert ranked.items == () and select_display(ranked) == ()
    assert ranked.context.max_total_cents == 0
    with pytest.raises(TypeError):
        rank_popularity(empty, None)


@settings(max_examples=25, deadline=None)
@given(st.integers(0, 10000), st.integers(1, 100), st.booleans())
def test_ranking_and_selection_never_add_or_change_eligible_candidates(budget, eta, diet):
    catalog = generate_catalog()
    eligible = eligible_catalog(
        catalog,
        profile(
            max_total_cents=budget,
            max_eta_minutes=eta,
            vegetarian_required=diet,
        ),
    )
    bound = bind_popularity(catalog, generate_popularity(catalog))
    ranked = rank_popularity(eligible, bound)
    assert set(ranked_ids(ranked)) == {item.offer.id for item in eligible.candidates}
    for item in select_display(ranked):
        assert item.candidate in eligible.candidates
        assert item.candidate.total_cents <= budget
        assert item.candidate.quote.eta_minutes <= eta
        assert not diet or item.candidate.offer.vegetarian_status == "yes"


def test_cli_reproduces_bundle_without_modifying_catalog(tmp_path):
    catalog_path = tmp_path / "catalog.json"
    original = generate_catalog().model_dump_json().encode("utf-8")
    catalog_path.write_bytes(original)
    output = tmp_path / "popularity.json"
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "tasteloop.popularity_fixture",
            "--catalog",
            str(catalog_path),
            "--seed",
            "42",
            "--output",
            str(output),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    assert output.read_bytes() == BUNDLED.read_bytes()
    assert catalog_path.read_bytes() == original


def test_cli_rejects_output_over_input_catalog(tmp_path):
    catalog_path = tmp_path / "catalog.json"
    original = generate_catalog().model_dump_json().encode("utf-8")
    catalog_path.write_bytes(original)
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "tasteloop.popularity_fixture",
            "--catalog",
            str(catalog_path),
            "--output",
            str(catalog_path),
        ],
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 2
    assert b"must be separate" in result.stderr
    assert catalog_path.read_bytes() == original


def test_persisted_authorized_snapshot_uses_its_own_bound_fixture(tmp_path):
    db = Database(DatabaseConfig(tmp_path / "ranking.sqlite3"))
    db.initialize_storage()
    try:
        initialize_schema(db)
        catalogs = [generate_catalog(seed=seed) for seed in (42, 43)]
        ids = [CatalogStore(db).import_catalog(c) for c in catalogs]
        store = SessionStore(db, clock=lambda: REFERENCE_AT)
        sessions = [store.create(s, "persona-02") for s in ids]
        service = EligibilityService(store)
        a = service.eligible(sessions[0].token, Constraints(max_total_cents=10000))
        b = service.eligible(sessions[1].token, Constraints(max_total_cents=10000))
        fixture = bind_popularity(catalogs[0], generate_popularity(catalogs[0]))
        before = store.read_profile(sessions[0].token)
        assert rank_popularity(a, fixture).context.snapshot_id == ids[0]
        with pytest.raises(ValueError, match="snapshot"):
            rank_popularity(b, fixture)
        assert store.read_profile(sessions[0].token) == before
        assert CatalogStore(db).load(ids[0]) == catalogs[0]
    finally:
        db.close()
