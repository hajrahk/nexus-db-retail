"""Tests for customer order history, status filtering, pagination, details, and ownership."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.schemas import CartLineInput, CheckoutRequest
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

TEST_SHARDS = ("ord_s1", "ord_s2", "ord_s3", "ord_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="ord_src", meta_schema="ord_meta")


def test_orders_endpoints_require_authentication(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))

    assert client.get("/api/retail/orders").status_code == 401
    assert client.get("/api/retail/orders/1").status_code == 401


@pytest.fixture
def orders_env(tmp_path):
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=4, products=6, orders=4, batch_size=4, seed=23, truncate=True), conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=TEST_SHARDS), cfg=TEST_CFG, replace=True, conn=conn)

        for s in TEST_SHARDS:
            conn.execute(f"UPDATE {s}.inventory SET quantity = 50")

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
def test_customer_order_history_filtering_pagination_and_ownership(orders_env):
    conn, svc, retail = orders_env

    # Create 2 orders for Alice (1 paid->processing, 1 pending) and 1 order for Bob
    o1 = retail.checkout(
        CheckoutRequest(
            branch_id=1,
            customer_name="Alice",
            customer_email="alice@nexus.local",
            payment_method="demo_card",
            items=[CartLineInput(product_id=1, quantity=2)],
        ),
        conn=conn,
    )
    o2 = retail.checkout(
        CheckoutRequest(
            branch_id=2,
            customer_name="Alice",
            customer_email="alice@nexus.local",
            payment_method="demo_cod",
            items=[CartLineInput(product_id=2, quantity=1)],
        ),
        conn=conn,
    )
    o_bob = retail.checkout(
        CheckoutRequest(
            branch_id=1,
            customer_name="Bob",
            customer_email="bob@nexus.local",
            payment_method="demo_card",
            items=[CartLineInput(product_id=1, quantity=1)],
        ),
        conn=conn,
    )

    # 1. Alice sees only her 2 orders
    all_alice = retail.list_customer_orders("alice@nexus.local", limit=10, offset=0, conn=conn)
    assert all_alice.total == 2
    assert {x.order_id for x in all_alice.items} == {o1.order_id, o2.order_id}

    # 2. Status filter: 'processing' matches 'paid' (o1), 'pending' matches o2
    proc = retail.list_customer_orders("alice@nexus.local", status="processing", conn=conn)
    assert proc.total == 1
    assert proc.items[0].order_id == o1.order_id
    assert proc.items[0].tracking_stage == "processing"

    pend = retail.list_customer_orders("alice@nexus.local", status="pending", conn=conn)
    assert pend.total == 1
    assert pend.items[0].order_id == o2.order_id

    # 3. Pagination (compare composite key (branch_id, order_id))
    page1 = retail.list_customer_orders("alice@nexus.local", limit=1, offset=0, conn=conn)
    page2 = retail.list_customer_orders("alice@nexus.local", limit=1, offset=1, conn=conn)
    assert len(page1.items) == 1 and len(page2.items) == 1
    assert (page1.items[0].branch_id, page1.items[0].order_id) != (
        page2.items[0].branch_id,
        page2.items[0].order_id,
    )

    # 4. Order detail returns items for Alice's order
    det = retail.get_customer_order("alice@nexus.local", o1.order_id, branch_id=1, conn=conn)
    assert det.order.order_id == o1.order_id
    assert len(det.items) == 1
    assert det.items[0].quantity == 2

    # 5. Ownership isolation: Alice cannot view Bob's order
    with pytest.raises(PermissionError, match="permission"):
        retail.get_customer_order("alice@nexus.local", o_bob.order_id, branch_id=1, conn=conn)

    # 6. Non-existent order raises FileNotFoundError
    with pytest.raises(FileNotFoundError):
        retail.get_customer_order("alice@nexus.local", 99999999, branch_id=1, conn=conn)

    # 7. WorkloadMonitor recorded order reads
    assert svc.monitor.get_summary()["total_queries"] >= 5
