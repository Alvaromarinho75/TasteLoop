"""Atomic import and verified reconstruction of immutable catalog snapshots."""

import argparse
import json
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from tasteloop.catalog import Catalog
from tasteloop.catalog_schema import (
    COLLECTIONS,
    initialize_schema,
    migrate_schema,
    require_schema,
    snapshots,
)
from tasteloop.database import Database, DatabaseConfig


class SnapshotConflict(ValueError):
    """An existing snapshot identity has different or damaged content."""


def checksum(catalog: Catalog) -> str:
    return sha256((catalog.model_dump_json(indent=2) + "\n").encode("utf-8")).hexdigest()


def snapshot_id(catalog: Catalog) -> str:
    identity = [catalog.catalog_version, str(catalog.seed), timestamp(catalog.reference_at)]
    return sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()


def timestamp(value: datetime) -> str:
    return value.isoformat(timespec="microseconds")


def _load(connection, identity: str) -> Catalog:
    row = (
        connection.execute(snapshots.select().where(snapshots.c.id == identity)).mappings().first()
    )
    if row is None:
        raise KeyError(identity)
    data = {
        "catalog_version": row["catalog_version"],
        "seed": int(row["seed"]),
        "reference_at": row["reference_at"],
    }
    for name, table in COLLECTIONS.items():
        records = connection.execute(
            table.select().where(table.c.snapshot_id == identity).order_by(table.c.position)
        ).mappings()
        data[name] = [
            {key: value for key, value in record.items() if key not in ("snapshot_id", "position")}
            for record in records
        ]
    catalog = Catalog.model_validate(data)
    if snapshot_id(catalog) != identity or checksum(catalog) != row["checksum"]:
        raise SnapshotConflict("stored snapshot content does not match its identity/checksum")
    return catalog


class CatalogStore:
    def __init__(self, database: Database):
        self.database = database

    def import_catalog(self, catalog: Catalog) -> str:
        # Revalidate nested model_construct/model_copy values before JSON can
        # turn a bool in an unvalidated integer field into 0/1.
        catalog = Catalog.model_validate(catalog.model_dump(mode="python"))
        identity = snapshot_id(catalog)
        digest = checksum(catalog)
        with self.database.engine.begin() as connection:
            require_schema(connection)
            existing = (
                connection.execute(snapshots.select().where(snapshots.c.id == identity))
                .mappings()
                .first()
            )
            if existing is not None:
                if existing["checksum"] != digest:
                    raise SnapshotConflict(
                        "same version, seed and reference time with different content"
                    )
                if _load(connection, identity) != catalog:
                    raise SnapshotConflict("stored snapshot differs from import")
                return identity
            connection.execute(
                snapshots.insert().values(
                    id=identity,
                    catalog_version=catalog.catalog_version,
                    seed=str(catalog.seed),
                    reference_at=timestamp(catalog.reference_at),
                    checksum=digest,
                )
            )
            for name, table in COLLECTIONS.items():
                records = []
                for position, record in enumerate(getattr(catalog, name)):
                    values = record.model_dump()
                    for key, value in values.items():
                        if isinstance(value, datetime):
                            values[key] = timestamp(value)
                        elif type(value) is int and not -(2**63) <= value < 2**63:
                            raise ValueError(f"{name}.{key} exceeds SQLite integer range")
                    records.append(dict(values, snapshot_id=identity, position=position))
                if records:
                    connection.execute(table.insert(), records)
            # Verify reconstruction before commit; an error rolls back every row.
            if _load(connection, identity) != catalog:
                raise SnapshotConflict("snapshot round trip changed content")
        return identity

    def load(self, identity: str) -> Catalog:
        with self.database.engine.begin() as connection:
            require_schema(connection)
            return _load(connection, identity)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["init", "import", "migrate"])
    parser.add_argument("--catalog", type=Path)
    args = parser.parse_args()
    if args.command != "import" and args.catalog is not None:
        parser.error(f"{args.command} does not accept --catalog; use import --catalog FILE")
    if args.command == "import" and args.catalog is None:
        parser.error("import requires --catalog FILE")
    database = Database(DatabaseConfig.from_environment())
    try:
        if args.command == "init":
            database.initialize_storage()
            initialize_schema(database)
        elif args.command == "migrate":
            migrate_schema(database)
        else:
            catalog = Catalog.model_validate_json(args.catalog.read_bytes())
            print(CatalogStore(database).import_catalog(catalog))
    finally:
        database.close()


if __name__ == "__main__":
    main()
