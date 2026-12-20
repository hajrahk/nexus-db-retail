"""Tests for NEXUS Retail cart validation, transactional checkout, rollback, and cache invalidation."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import AuthUser
from nexus_db.api.retail.schemas import CartLineInput, CartValidateRequest, CheckoutRequest
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import QueryRequest, ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

TEST_SHARDS = ("chk_s1", "chk_s2", "chk_s3", "chk_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="chk_src", meta_schema="chk_meta")


def test_cart_and_checkout_require_authentication(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))

    assert client.post("/api/retail/cart/validate", json={"branch_id": 1, "items": [{"product_id": 1, "quantity": 1}]}).status_code == 401
    assert (
        client.post(
            "/api/retail/checkout",
            json={
                "branch_id": 1,
                "customer_name": "Ali",
                "customer_email": "ali@example.com",
                "payment_method": "demo_card",
                "items": [{"product_id": 1, "quantity": 1}],
            },
        ).status_code
        == 401
    )


@pytest.fixture
def checkout_env(tmp_path):
    """Isolated 4-shard PostgreSQL transaction rolled back after each test."""
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=4, products=6, orders=4, batch_size=4, seed=19, truncate=True), conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=TEST_SHARDS), cfg=TEST_CFG, replace=True, conn=conn)

        mock_tel = MagicMock()
        mock_tel.is_available.return_value = False
        mock_tel.record_event.return_value = False
        svc = NexusService(shard_cfg=TEST_CFG, benchmark_dir=tmp_path, telemetry=mock_tel)
        retail = RetailService(svc)
        yield conn, svc, retail
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_cart_validation_and_atomic_checkout_with_cache_invalidation(checkout_env):
    conn, svc, retail = checkout_env
    # Warm cache with an inventory lookup on branch 1
    svc.router.execute(QueryRequest(query_type="inventory_lookup", branch_id=1, limit=5), conn=conn, use_cache=True)
    assert svc.cache.get_stats().current_size == 1

    # Set known stock for product 1 at branch 1
    shard = retail.nexus.router.cfg.shard_names[0]
    from nexus_db.sharding.metadata import load_active_placement_map

    _, placement = load_active_placement_map(conn, TEST_CFG)
    shard = placement[1]
    conn.execute(f"UPDATE {shard}.inventory SET quantity = 10 WHERE branch_id = 1 AND product_id = 1")

    # 1. Valid cart check
    val_ok = retail.validate_cart(
        CartValidateRequest(branch_id=1, items=[CartLineInput(product_id=1, quantity=3)]),
        conn=conn,
    )
    assert val_ok.valid is True
    assert val_ok.items[0].available_quantity == 10

    # 2. Excessive quantity check
    val_bad = retail.validate_cart(
        CartValidateRequest(branch_id=1, items=[CartLineInput(product_id=1, quantity=25)]),
        conn=conn,
    )
    assert val_bad.valid is False
    assert "Only 10 available" in (val_bad.items[0].issue or "")

    # 3. Atomic checkout succeeds, deducts stock, invalidates cache, records write telemetry
    conf = retail.checkout(
        CheckoutRequest(
            branch_id=1,
            customer_name="Sara Tariq",
            customer_email="sara@nexus.local",
            payment_method="demo_card",
            items=[CartLineInput(product_id=1, quantity=3)],
        ),
        conn=conn,
    )
    assert conf.shard_name == shard
    assert conf.status == "paid"
    assert conf.invalidated_cache_entries == 1
    assert svc.cache.get_stats().current_size == 0

    inv_after = conn.execute(
        f"SELECT quantity FROM {shard}.inventory WHERE branch_id = 1 AND product_id = 1"
    ).fetchone()
    assert int(inv_after["quantity"]) == 7

    summary = svc.monitor.get_summary()
    assert summary["access_modes"].get("write", 0) == 1


@requires_db
def test_checkout_insufficient_stock_rolls_back_cleanly(checkout_env):
    conn, svc, retail = checkout_env
    from nexus_db.sharding.metadata import load_active_placement_map

    _, placement = load_active_placement_map(conn, TEST_CFG)
    shard = placement[1]
    conn.execute(f"UPDATE {shard}.inventory SET quantity = 2 WHERE branch_id = 1 AND product_id = 1")
    orders_before = int(conn.execute(f"SELECT COUNT(*) AS c FROM {shard}.orders").fetchone()["c"])

    # Use a savepoint to verify checkout failure leaves orders/inventory untouched
    conn.execute("SAVEPOINT sp_checkout")
    with pytest.raises(ValueError, match="Insufficient stock"):
        retail.checkout(
            CheckoutRequest(
                branch_id=1,
                customer_name="Bilal",
                customer_email="bilal@nexus.local",
                payment_method="demo_cod",
                items=[CartLineInput(product_id=1, quantity=5)],
            ),
            conn=conn,
        )
    conn.execute("ROLLBACK TO SAVEPOINT sp_checkout")

    orders_after = int(conn.execute(f"SELECT COUNT(*) AS c FROM {shard}.orders").fetchone()["c"])
    inv_after = int(
        conn.execute(f"SELECT quantity FROM {shard}.inventory WHERE branch_id = 1 AND product_id = 1").fetchone()["quantity"]
    )
    assert orders_after == orders_before
    assert inv_after == 2
    assert svc.monitor.get_summary()["failed_queries"] >= 1
