"""Relational catalog schema, version 1. Definitions do not perform IO."""

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    inspect,
    select,
)

from tasteloop.database import Database

SCHEMA_VERSION = 1
metadata = MetaData()
schema_version = Table(
    "schema_version",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("version", Integer, nullable=False),
    CheckConstraint("id = 1"),
)
snapshots = Table(
    "catalog_snapshots",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("catalog_version", Text, nullable=False),
    Column("seed", Text, nullable=False),  # Python fixture seeds are unbounded integers.
    Column("reference_at", Text, nullable=False),
    Column("checksum", Text, nullable=False),
    UniqueConstraint("catalog_version", "seed", "reference_at"),
)


def entity(name, *columns, quote=False, constraints=()):
    return Table(
        name,
        metadata,
        Column(
            "snapshot_id",
            Text,
            ForeignKey("catalog_snapshots.id"),
            primary_key=True,
            nullable=False,
        ),
        *([] if quote else [Column("id", Text, primary_key=True, nullable=False)]),
        Column("position", Integer, nullable=False),
        *columns,
        UniqueConstraint("snapshot_id", "position"),
        CheckConstraint("position >= 0"),
        *constraints,
    )


def integer_check(name, minimum=0):
    return CheckConstraint(f"typeof({name}) = 'integer' AND {name} >= {minimum}")


restaurants = entity(
    "restaurants",
    Column("name", Text, nullable=False),
    Column("categories", JSON, nullable=False),
)
areas = entity("areas", Column("name", Text, nullable=False))
offers = entity(
    "offers",
    Column("restaurant_id", Text, nullable=False),
    Column("meal_name", Text, nullable=False),
    Column("price_cents", Integer, nullable=False),
    Column("vegetarian_status", Text, nullable=False),
    Column("available", Boolean(create_constraint=True), nullable=False),
    constraints=(
        ForeignKeyConstraint(
            ["snapshot_id", "restaurant_id"], ["restaurants.snapshot_id", "restaurants.id"]
        ),
        integer_check("price_cents"),
        CheckConstraint("vegetarian_status IN ('yes', 'no', 'unknown')"),
    ),
)
quotes = entity(
    "quotes",
    Column("offer_id", Text, primary_key=True, nullable=False),
    Column("area_id", Text, primary_key=True, nullable=False),
    Column("fee_cents", Integer, nullable=False),
    Column("eta_minutes", Integer, nullable=False),
    Column("updated_at", Text, nullable=False),
    Column("valid_until", Text, nullable=False),
    quote=True,
    constraints=(
        ForeignKeyConstraint(["snapshot_id", "offer_id"], ["offers.snapshot_id", "offers.id"]),
        ForeignKeyConstraint(["snapshot_id", "area_id"], ["areas.snapshot_id", "areas.id"]),
        integer_check("fee_cents"),
        integer_check("eta_minutes", 1),
        CheckConstraint("valid_until > updated_at"),
    ),
)
personas = entity(
    "personas",
    Column("name", Text, nullable=False),
    Column("area_id", Text, nullable=False),
    Column("max_total_cents", Integer, nullable=False),
    Column("max_eta_minutes", Integer, nullable=False),
    Column("vegetarian_required", Boolean(create_constraint=True)),
    Column("preferred_categories", JSON, nullable=False),
    constraints=(
        ForeignKeyConstraint(["snapshot_id", "area_id"], ["areas.snapshot_id", "areas.id"]),
        integer_check("max_total_cents"),
        integer_check("max_eta_minutes", 1),
    ),
)
COLLECTIONS = {
    "restaurants": restaurants,
    "areas": areas,
    "offers": offers,
    "quotes": quotes,
    "personas": personas,
}


class SchemaMismatch(ValueError):
    """Schema requires an explicit migration, never an automatic reset."""


def require_schema(connection):
    if set(inspect(connection).get_table_names()) != set(metadata.tables):
        raise SchemaMismatch(
            "catalog schema missing or incompatible; initialize or migrate explicitly"
        )
    if connection.execute(select(schema_version)).all() != [(1, SCHEMA_VERSION)]:
        raise SchemaMismatch("unsupported catalog schema version; explicit migration required")


def initialize_schema(database: Database) -> None:
    """Create v1 only in an empty SQLite database. Preserve existing schemas."""
    with database.engine.begin() as connection:
        if inspect(connection).get_table_names():
            require_schema(connection)
            return
        metadata.create_all(connection)
        connection.execute(schema_version.insert().values(id=1, version=SCHEMA_VERSION))
