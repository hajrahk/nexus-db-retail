"""Connection and schema tests.

Database tests are SKIPPED automatically if PostgreSQL is unreachable,
so the unit tests still run on any machine. Constraint tests run inside a
transaction that is always rolled back, so no data is left behind.
"""

import psycopg
import pytest

from nexus_db import config
from nexus_db.database import schema
from nexus_db.database.connection import check_connection

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


# ---------------- Unit tests (no database needed) ----------------
def test_connect_kwargs_come_from_config():
    kw = config.postgres.connect_kwargs()
    assert kw["host"] == config.postgres.host
    assert kw["dbname"] == config.postgres.dbname
    assert kw["user"] == config.postgres.user


def test_schema_sql_files_exist_and_define_all_tables():
    text = (schema.SQL_DIR / "schema.sql").read_text(encoding="utf-8").lower()
    for table in schema.EXPECTED_TABLES:
        assert f"create table if not exists {table}" in text
    for index in schema.EXPECTED_INDEXES:
        assert index in text


def test_check_connection_message_never_leaks_password():
    _, msg = check_connection()
    if config.postgres.password:
        assert config.postgres.password not in msg


# ---------------- Integration tests (need PostgreSQL) ----------------
@pytest.fixture(scope="module")
def initialized():
    schema.init_schema()  # idempotent
    return True


@pytest.fixture
def tx(initialized):
    """A raw connection whose changes are always rolled back."""
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_connection_works():
    assert DB_OK and "PostgreSQL" in DB_MSG


@requires_db
def test_all_tables_and_indexes_exist(initialized):
    assert schema.verify_schema() == {"missing_tables": [], "missing_indexes": []}


@requires_db
def test_init_schema_is_idempotent(initialized):
    schema.init_schema()
    assert schema.verify_schema()["missing_tables"] == []


def _seed(conn):
    conn.execute(
        "INSERT INTO branches (branch_id, branch_code, name, city, region) VALUES (%s, %s, %s, %s, %s)",
        (9001, "TEST-9001", "Test Branch", "Lahore", "Punjab"),
    )
    product_id = conn.execute(
        "INSERT INTO products (sku, name, category, unit_price) VALUES (%s, %s, %s, %s) RETURNING product_id",
        ("TEST-SKU-1", "Test Product", "Testing", 9.99),
    ).fetchone()[0]
    return 9001, product_id


@requires_db
def test_valid_order_flow(tx):
    branch_id, product_id = _seed(tx)
    tx.execute("INSERT INTO inventory (branch_id, product_id, quantity) VALUES (%s, %s, %s)", (branch_id, product_id, 50))
    order_id = tx.execute(
        "INSERT INTO orders (branch_id, customer_name, total_amount) VALUES (%s, %s, %s) RETURNING order_id",
        (branch_id, "Ali", 19.98),
    ).fetchone()[0]
    tx.execute(
        "INSERT INTO order_items (branch_id, order_id, line_no, product_id, quantity, unit_price) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (branch_id, order_id, 1, product_id, 2, 9.99),
    )
    count = tx.execute("SELECT COUNT(*) FROM order_items WHERE order_id = %s", (order_id,)).fetchone()[0]
    assert count == 1


@requires_db
def test_negative_inventory_rejected(tx):
    branch_id, product_id = _seed(tx)
    with pytest.raises(psycopg.errors.CheckViolation):
        tx.execute("INSERT INTO inventory (branch_id, product_id, quantity) VALUES (%s, %s, %s)", (branch_id, product_id, -1))


@requires_db
def test_invalid_order_status_rejected(tx):
    branch_id, _ = _seed(tx)
    with pytest.raises(psycopg.errors.CheckViolation):
        tx.execute("INSERT INTO orders (branch_id, customer_name, status) VALUES (%s, %s, %s)", (branch_id, "Sara", "lost"))


@requires_db
def test_order_item_requires_existing_order(tx):
    branch_id, product_id = _seed(tx)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        tx.execute(
            "INSERT INTO order_items (branch_id, order_id, line_no, product_id, quantity, unit_price) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (branch_id, 999999999, 1, product_id, 1, 1.00),
        )
