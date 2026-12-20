"""Tests for NEXUS Retail admin dashboard, RBAC, order management, and cache invalidation."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import AuthUser
from nexus_db.api.retail.schemas import (
    AdminOrderStatusUpdateRequest,
    CartLineInput,
    CheckoutRequest,
)
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import QueryRequest, ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

TEST_SHARDS = ("adm_s1", "adm_s2", "adm_s3", "adm_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="adm_src", meta_schema="adm_meta")


def test_admin_endpoints_enforce_auth_rbac_and_validation(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    mock_tel.last_error = "offline"
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))

    # Unauthenticated -> 401
    assert client.get("/api/retail/admin/orders").status_code == 401
    assert client.get("/api/retail/admin/orders/1").status_code == 401
    assert client.patch("/api/retail/admin/orders/1/status", json={"branch_id": 1, "status": "shipped"}).status_code == 401

    # Customer -> 403
    cust_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=20, email="cust@nexus.local", full_name="Cust", role="customer")
    )
    cust_h = {"Authorization": f"Bearer {cust_tok}"}
    assert client.get("/api/retail/admin/orders", headers=cust_h).status_code == 403
    assert client.get("/api/retail/admin/orders/1", headers=cust_h).status_code == 403
    assert client.patch("/api/retail/admin/orders/1/status", headers=cust_h, json={"branch_id": 1, "status": "shipped"}).status_code == 403

    # Admin with invalid status -> 422
    adm_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=1, email="adm@nexus.local", full_name="Admin", role="admin")
    )
    bad = client.patch(
        "/api/retail/admin/orders/1/status",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"branch_id": 1, "status": "lost"},
    )
    assert bad.status_code == 422


@requires_db
def test_admin_overview_real_metrics_live(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    mock_tel.last_error = "offline"
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))
    adm_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=1, email="adm@nexus.local", full_name="Admin", role="admin")
    )
    resp = client.get("/api/retail/admin/overview", headers={"Authorization": f"Bearer {adm_tok}"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_orders"] == 100000
    assert data["total_revenue"] > 0
    assert data["low_stock_items"] > 0


@pytest.fixture
def admin_tx(tmp_path):
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=4, products=6, orders=8, batch_size=8, seed=31, truncate=True), conn=conn)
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
def test_admin_order_search_update_and_cache_invalidation(admin_tx):
    conn, svc, retail = admin_tx

    order = retail.checkout(
        CheckoutRequest(
            branch_id=1,
            customer_name="Zainab",
            customer_email="zainab@nexus.local",
            payment_method="demo_cod",
            items=[CartLineInput(product_id=1, quantity=2)],
        ),
        conn=conn,
    )
    assert order.status == "pending"

    # Warm orders cache
    svc.router.execute(QueryRequest(query_type="orders_search", branch_id=1, limit=5), conn=conn, use_cache=True)
    assert svc.cache.get_stats().current_size == 1

    # Search by customer email
    found = retail.list_admin_orders(search="zainab@nexus.local", limit=5, offset=0, conn=conn)
    assert found.total == 1
    assert found.items[0].order_id == order.order_id

    # Admin detail lookup
    detail = retail.get_admin_order(order.order_id, branch_id=1, conn=conn)
    assert detail.customer_email == "zainab@nexus.local"

    # Update status to 'shipped' -> invalidates orders cache and records write telemetry
    upd = retail.update_admin_order_status(
        order.order_id,
        AdminOrderStatusUpdateRequest(branch_id=1, status="shipped"),
        conn=conn,
    )
    assert upd.order.status == "shipped"
    assert upd.order.tracking_stage == "processing"
    assert upd.invalidated_cache_entries == 1
    assert svc.cache.get_stats().current_size == 0
    assert svc.monitor.get_summary()["access_modes"].get("write", 0) >= 2
