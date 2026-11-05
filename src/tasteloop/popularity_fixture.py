"""Artificial aggregate counts, separate from catalog and private session data."""

import argparse
import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from tasteloop.catalog import Catalog, Identifier
from tasteloop.catalog_store import checksum, snapshot_id

Digest = Annotated[str, Field(strict=True, pattern=r"^[0-9a-f]{64}$")]
GENERATOR = "sha256-counts-v1"


class OfferCount(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    offer_id: Identifier
    count: Annotated[int, Field(strict=True, ge=0, le=1000)]


def _digest(payload: dict) -> str:
    data = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(data.encode("ascii")).hexdigest()


def _count(seed: int, offer_id: str) -> int:
    # No price, category, persona, relevance label, wall clock or private data.
    data = json.dumps([GENERATOR, seed, offer_id], separators=(",", ":"))
    return int.from_bytes(sha256(data.encode("ascii")).digest(), "big") % 1001


class PopularityFixture(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    fixture_version: Literal["synthetic-popularity-v1"] = "synthetic-popularity-v1"
    generator_version: Literal["sha256-counts-v1"] = "sha256-counts-v1"
    origin: Literal["artificial-counts-no-user-data"] = "artificial-counts-no-user-data"
    seed: StrictInt
    snapshot_id: Digest
    catalog_checksum: Digest
    counts: Annotated[tuple[OfferCount, ...], Field(min_length=1)]
    checksum: Digest

    @model_validator(mode="after")
    def verify(self) -> Self:
        ids = tuple(row.offer_id for row in self.counts)
        if ids != tuple(sorted(set(ids))):
            raise ValueError("popularity rows must have unique, sorted offer IDs")
        if self.checksum != _digest(self.model_dump(mode="python", exclude={"checksum"})):
            raise ValueError("popularity fixture checksum mismatch")
        if any(row.count != _count(self.seed, row.offer_id) for row in self.counts):
            raise ValueError("counts do not reproduce the declared synthetic generator")
        return self


@dataclass(frozen=True)
class BoundPopularity:
    """Server-owned artifact prepared by bind_popularity, not a credential."""

    fixture: PopularityFixture
    catalog_offer_ids: tuple[str, ...]


def generate_popularity(catalog: Catalog, *, seed: int = 42) -> PopularityFixture:
    catalog = Catalog.model_validate(catalog.model_dump(mode="python"))
    if type(seed) is not int:
        raise TypeError("popularity seed must be an integer")
    payload = {
        "fixture_version": "synthetic-popularity-v1",
        "generator_version": GENERATOR,
        "origin": "artificial-counts-no-user-data",
        "seed": seed,
        "snapshot_id": snapshot_id(catalog),
        "catalog_checksum": checksum(catalog),
        "counts": [
            {"offer_id": offer.id, "count": _count(seed, offer.id)}
            for offer in sorted(catalog.offers, key=lambda offer: offer.id)
        ],
    }
    return PopularityFixture.model_validate(payload | {"checksum": _digest(payload)})


def bind_popularity(catalog: Catalog, fixture: PopularityFixture) -> BoundPopularity:
    """Verify complete catalog coverage before a policy receives the artifact."""
    catalog = Catalog.model_validate(catalog.model_dump(mode="python"))
    fixture = PopularityFixture.model_validate(fixture.model_dump(mode="python"))
    if fixture.snapshot_id != snapshot_id(catalog) or fixture.catalog_checksum != checksum(catalog):
        raise ValueError("popularity fixture does not match catalog snapshot/content")
    ids = tuple(sorted(offer.id for offer in catalog.offers))
    if tuple(row.offer_id for row in fixture.counts) != ids:
        raise ValueError("popularity fixture must cover every catalog offer exactly once")
    return BoundPopularity(fixture, ids)


def load_popularity(path: Path, catalog: Catalog) -> BoundPopularity:
    # Missing/invalid data fails; no zero imputation or automatic regeneration.
    return bind_popularity(catalog, PopularityFixture.model_validate_json(path.read_bytes()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.resolve() == args.catalog.resolve() or (
        args.output.exists() and args.output.samefile(args.catalog)
    ):
        parser.error("popularity output must be separate from the input catalog")
    catalog = Catalog.model_validate_json(args.catalog.read_bytes())
    fixture = generate_popularity(catalog, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((fixture.model_dump_json(indent=2) + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
