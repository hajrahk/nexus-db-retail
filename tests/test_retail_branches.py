"""Tests for NEXUS Retail admin branch listing, inventory filtering, updates, RBAC, and cache invalidation."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import AuthUser
from nexus_db.api.retail.schemas import AdminInventoryUpdateRequest
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import QueryRequest, ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

TEST_SHARDS = ("br_s1", "br_s2", "br_s3", "br_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="br_src", meta_schema="br_meta")


def test_branch_and_inventory_endpoints_enforce_rbac_and_validation(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    mock_tel.last_error = "offline"
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))

    # Unauthenticated -> 401
    assert client.get("/api/retail/admin/branches").status_code == 401
    assert client.get("/api/retail/admin/branches/1/inventory").status_code == 401
    assert client.patch("/api/retail/admin/branches/1/inventory/1", json={"quantity": 10}).status_code == 401

    # Customer -> 403
    cust_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=20, email="cust@nexus.local", full_name="Cust", role="customer")
    )
    cust_h = {"Authorization": f"Bearer {cust_tok}"}
    assert client.get("/api/retail/admin/branches", headers=cust_h).status_code == 403
    assert client.get("/api/retail/admin/branches/1/inventory", headers=cust_h).status_code == 403
    assert client.patch("/api/retail/admin/branches/1/inventory/1", headers=cust_h, json={"quantity": 10}).status_code == 403

    # Admin with negative quantity -> 422
    adm_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=1, email="adm@nexus.local", full_name="Admin", role="admin")
    )
    bad = client.patch(
        "/api/retail/admin/branches/1/inventory/1",
        headers={"Authorization": f"Bearer {adm_tok}"},
        json={"quantity": -5},
    )
    assert bad.status_code == 422


@requires_db
def test_admin_branches_lists_all_50_live(tmp_path):
    mock_tel = MagicMock()
    mock_tel.is_available.return_value = False
    mock_tel.last_error = "offline"
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))
    adm_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=1, email="adm@nexus.local", full_name="Admin", role="admin")
    )
    resp = client.get("/api/retail/admin/branches", headers={"Authorization": f"Bearer {adm_tok}"})
    assert resp.status_code == 200
    assert len(resp.json()) == 50


@pytest.fixture
def branch_tx(tmp_path):
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=4, products=8, orders=4, batch_size=4, seed=41, truncate=True), conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=TEST_SHARDS), cfg=TEST_CFG, replace=True, conn=conn)

        mock_tel = MagicMock()
        mock_tel.is_available.return_value = True
        mock_tel.record_event.return_value = True
        svc = NexusService(shard_cfg=TEST_CFG, benchmark_dir=tmp_path, telemetry=mock_tel)
        retail = RetailService(svc)
        yield conn, svc, retail, mock_tel
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_branch_inventory_filtering_update_and_cache_invalidation(branch_tx):
    conn, svc, retail, mock_tel = branch_tx
    from nexus_db.sharding.metadata import load_active_placement_map

    _, placement = load_active_placement_map(conn, TEST_CFG)
    shard = placement[1]
    conn.execute(f"UPDATE {shard}.inventory SET quantity = 2, reorder_level = 10 WHERE branch_id = 1 AND product_id = 1")
    conn.execute(f"UPDATE {shard}.inventory SET quantity = 100, reorder_level = 10 WHERE branch_id = 1 AND product_id = 2")

    # 1. Low-stock filter via QueryRouter
    low = retail.get_admin_branch_inventory(1, low_stock_only=True, limit=10, offset=0, conn=conn)
    assert low.routing.shards_contacted == 1
    assert any(i.product_id == 1 and i.stock_status == "low_stock" for i in low.items)
    assert all(i.product_id != 2 for i in low.items)

    # 2. Warm product cache too
    svc.router.execute(QueryRequest(query_type="reference_products", limit=5), conn=conn, use_cache=True)
    assert svc.cache.get_stats().current_size == 2

    # 3. Update stock -> invalidates both inventory and products cache entries & records telemetry
    upd = retail.update_admin_inventory(1, 1, AdminInventoryUpdateRequest(quantity=45, reorder_level=10), conn=conn)
    assert upd.item.quantity == 45
    assert upd.item.stock_status == "in_stock"
    assert upd.shard_name == shard
    assert upd.invalidated_cache_entries == 2
    assert svc.cache.get_stats().current_size == 0
    assert svc.monitor.get_summary()["access_modes"].get("write", 0) == 1
    assert mock_tel.record_event.call_count >= 2
