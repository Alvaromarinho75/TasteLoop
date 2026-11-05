"""Versioned domain schema. Definitions do not perform IO."""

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

SCHEMA_VERSION = 2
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

# v1 catalog tables are unchanged; v2 adds only session-owned data.
V1_TABLES = frozenset(metadata.tables)
sessions = Table(
    "demo_sessions",
    metadata,
    Column("id", Text, primary_key=True, nullable=False),
    Column("token_hash", Text, nullable=False, unique=True),
    Column("snapshot_id", Text, nullable=False),
    Column("persona_id", Text, nullable=False),
    Column("created_at", Text, nullable=False),
    Column("expires_at", Text, nullable=False),
    UniqueConstraint("id", "snapshot_id"),
    ForeignKeyConstraint(["snapshot_id", "persona_id"], ["personas.snapshot_id", "personas.id"]),
    CheckConstraint("expires_at > created_at"),
)
profiles = Table(
    "preference_profiles",
    metadata,
    Column("session_id", Text, primary_key=True, nullable=False),
    Column("snapshot_id", Text, nullable=False),
    Column("area_id", Text, nullable=False),
    Column("max_total_cents", Integer, nullable=False),
    Column("max_eta_minutes", Integer, nullable=False),
    Column("vegetarian_required", Boolean(create_constraint=True)),
    Column("preferred_categories", JSON, nullable=False),
    Column("derived_weights", JSON, nullable=False),
    Column("version", Integer, nullable=False),
    ForeignKeyConstraint(
        ["session_id", "snapshot_id"],
        ["demo_sessions.id", "demo_sessions.snapshot_id"],
        ondelete="CASCADE",
    ),
    ForeignKeyConstraint(["snapshot_id", "area_id"], ["areas.snapshot_id", "areas.id"]),
    integer_check("max_total_cents"),
    integer_check("max_eta_minutes", 1),
    integer_check("version", 1),
)


class SchemaMismatch(ValueError):
    """Schema requires an explicit migration, never an automatic reset."""


def _require_version(connection, version):
    expected = V1_TABLES if version == 1 else set(metadata.tables)
    if set(inspect(connection).get_table_names()) != expected:
        raise SchemaMismatch(
            "catalog schema missing or incompatible; initialize or migrate explicitly"
        )
    if connection.execute(select(schema_version)).all() != [(1, version)]:
        raise SchemaMismatch("unsupported catalog schema version; explicit migration required")


def require_schema(connection):
    _require_version(connection, SCHEMA_VERSION)


def initialize_schema(database: Database) -> None:
    """Create the current schema only in a database without tables."""
    with database.engine.begin() as connection:
        if inspect(connection).get_table_names():
            require_schema(connection)
            return
        metadata.create_all(connection)
        connection.execute(schema_version.insert().values(id=1, version=SCHEMA_VERSION))


def migrate_schema(database: Database) -> None:
    """Explicit, atomic v1 -> v2 migration; never reset or silently adopt a schema."""
    with database.engine.begin() as connection:
        if set(inspect(connection).get_table_names()) == set(metadata.tables):
            require_schema(connection)
            return
        _require_version(connection, 1)
        sessions.create(connection)
        profiles.create(connection)
        connection.execute(
            schema_version.update().where(schema_version.c.id == 1).values(version=SCHEMA_VERSION)
        )
        require_schema(connection)
