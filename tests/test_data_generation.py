"""Unit and integration tests for synthetic dataset generation."""

from __future__ import annotations

from decimal import Decimal

import psycopg
import pytest

from nexus_db import config
from nexus_db.data_generation import GenerationConfig, populate_database, validate_database
from nexus_db.data_generation.generator import ORDER_STATUSES, ProductMeta, RetailDatasetGenerator
from nexus_db.database import schema
from nexus_db.database.connection import check_connection

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


# ---------------- Unit tests (no database needed) ----------------
def test_generation_is_reproducible_with_same_seed():
    cfg = GenerationConfig(branches=4, products=20, orders=30, seed=123)
    g1 = RetailDatasetGenerator(cfg)
    g2 = RetailDatasetGenerator(cfg)

    b1 = g1.generate_branches()
    b2 = g2.generate_branches()
    assert [(b.branch_id, b.branch_code, b.city) for b in b1] == [
        (b.branch_id, b.branch_code, b.city) for b in b2
    ]

    p1, w1, m1 = g1.generate_products()
    p2, w2, m2 = g2.generate_products()
    assert p1 == p2
    assert list(m1) == list(m2)


def test_different_seeds_produce_different_orders():
    cfg1 = GenerationConfig(branches=3, products=15, orders=20, seed=1)
    cfg2 = GenerationConfig(branches=3, products=15, orders=20, seed=2)
    g1 = RetailDatasetGenerator(cfg1)
    g2 = RetailDatasetGenerator(cfg2)

    b1 = g1.generate_branches()
    b2 = g2.generate_branches()
    prods = [ProductMeta(i + 1, Decimal("10.00"), 1.0 / 15, i == 0) for i in range(15)]

    o1, _ = g1.generate_order_batch(20, b1, prods)
    o2, _ = g2.generate_order_batch(20, b2, prods)
    assert o1 != o2


def test_inventory_covers_all_branch_product_pairs():
    cfg = GenerationConfig(branches=4, products=12, orders=10, seed=99)
    gen = RetailDatasetGenerator(cfg)
    branches = gen.generate_branches()
    prods = [ProductMeta(i + 1, Decimal("15.50"), 1.0 / 12, i == 0) for i in range(12)]
    inv = gen.generate_inventory_rows(branches, prods)
    pairs = {(row[0], row[1]) for row in inv}
    assert len(inv) == 4 * 12
    assert len(pairs) == 4 * 12
    assert all(row[2] >= 0 and row[3] >= 0 for row in inv)


def test_order_totals_match_sum_of_items():
    cfg = GenerationConfig(branches=3, products=10, orders=25, seed=7)
    gen = RetailDatasetGenerator(cfg)
    branches = gen.generate_branches()
    prods = [ProductMeta(i + 1, Decimal("20.00"), 1.0 / 10, i < 2) for i in range(10)]
    orders, items_list = gen.generate_order_batch(25, branches, prods)

    for ord_row, items in zip(orders, items_list):
        _, _, _, status, _, total = ord_row
        assert status in ORDER_STATUSES
        expected = sum(qty * price for _, _, _, qty, price in items)
        assert total == expected
        line_nos = [line for _, line, _, _, _ in items]
        assert line_nos == list(range(1, len(items) + 1))


# ---------------- Integration tests (rolled back, preserves DB) ----------------
@pytest.fixture
def tx():
    schema.init_schema()
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_small_seed_and_validation_in_transaction(tx):
    cfg = GenerationConfig(branches=3, products=15, orders=40, batch_size=20, seed=42, truncate=True)
    counts = populate_database(cfg, conn=tx)
    assert counts["branches"] == 3
    assert counts["products"] == 15
    assert counts["inventory"] == 45
    assert counts["orders"] == 40
    assert 80 <= counts["order_items"] <= 200

    report = validate_database(conn=tx)
    assert report["ok"] is True
    assert report["orphan_order_items"] == 0
    assert report["mismatched_order_totals"] == 0


@requires_db
def test_rerun_without_truncate_aborts_safely(tx):
    cfg = GenerationConfig(branches=2, products=5, orders=10, batch_size=10, seed=42, truncate=True)
    populate_database(cfg, conn=tx)

    cfg_no_trunc = GenerationConfig(branches=2, products=5, orders=10, batch_size=10, seed=42, truncate=False)
    with pytest.raises(RuntimeError, match="truncate"):
        populate_database(cfg_no_trunc, conn=tx)
