"""Schema management: create / drop / inspect the NEXUS DB tables."""

from __future__ import annotations

from pathlib import Path

from nexus_db.database.connection import get_connection

SQL_DIR = Path(__file__).resolve().parent / "sql"

EXPECTED_TABLES = ("branches", "products", "inventory", "orders", "order_items")
EXPECTED_INDEXES = (
    "idx_products_category",
    "idx_inventory_product",
    "idx_inventory_low_stock",
    "idx_orders_branch_date",
    "idx_orders_status_date",
    "idx_order_items_product",
)


def _read_sql(filename: str) -> str:
    return (SQL_DIR / filename).read_text(encoding="utf-8")


def init_schema() -> None:
    """Create all tables and indexes (idempotent)."""
    with get_connection() as conn:
        conn.execute(_read_sql("schema.sql"))


def drop_schema() -> None:
    """Drop all NEXUS DB tables. Destroys data!"""
    with get_connection() as conn:
        conn.execute(_read_sql("drop_schema.sql"))


def list_tables(schema: str = "public") -> list[str]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = %s AND table_type = 'BASE TABLE' ORDER BY table_name",
            (schema,),
        ).fetchall()
    return [r["table_name"] for r in rows]


def list_indexes(schema: str = "public") -> list[dict]:
    with get_connection() as conn:
        return conn.execute(
            "SELECT tablename, indexname, indexdef FROM pg_indexes "
            "WHERE schemaname = %s ORDER BY tablename, indexname",
            (schema,),
        ).fetchall()


def verify_schema() -> dict[str, list[str]]:
    """Return any missing tables / indexes. Empty lists mean the schema is complete."""
    tables = set(list_tables())
    indexes = {r["indexname"] for r in list_indexes()}
    return {
        "missing_tables": [t for t in EXPECTED_TABLES if t not in tables],
        "missing_indexes": [i for i in EXPECTED_INDEXES if i not in indexes],
    }
