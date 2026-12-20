"""End-to-end integration tests for NEXUS Retail + NEXUS DB monitoring, caching, hotspots, and MongoDB telemetry."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import AuthUser
from nexus_db.api.retail.schemas import (
    AdminInventoryUpdateRequest,
    AdminOrderStatusUpdateRequest,
    CartLineInput,
    CheckoutRequest,
)
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.optimizer.telemetry import MongoTelemetryStore
from nexus_db.sharding import ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

MON_SHARDS = ("mon_s1", "mon_s2", "mon_s3", "mon_s4")
MON_CFG = ShardConfig(shard_names=MON_SHARDS, source_schema="mon_src", meta_schema="mon_meta")


@requires_db
def test_retail_reads_cache_hotspots_overview_and_telemetry(tmp_path):
    """Product searches, views, and cart validation feed WorkloadMonitor, CacheManager, HotspotDetector, Advisor, and Overview."""
    mock_tel = MagicMock(spec=MongoTelemetryStore)
    mock_tel.is_available.return_value = True
    mock_tel.record_event.return_value = True
    mock_tel.last_error = None

    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    app = create_app(service=svc)
    client = TestClient(app)

    # Shared engine instances preserved on app.state
    assert app.state.nexus_service is svc

    cust_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=201, email="shopper@nexus.local", full_name="Shopper", role="customer")
    )
    cust_h = {"Authorization": f"Bearer {cust_tok}"}

    # 1. Product search at branch 1 (cache miss -> DB read)
    search_resp = client.get("/api/retail/products?branch_id=1&limit=5", headers=cust_h)
    assert search_resp.status_code == 200
    assert search_resp.json()["routing"]["cache_hit"] is False

    # 2. Repeated product view at branch 1 (miss then hits) + cart inventory validation
    for idx in range(9):
        prod_resp = client.get("/api/retail/products/1?branch_id=1", headers=cust_h)
        assert prod_resp.status_code == 200
        assert prod_resp.json()["routing"]["cache_hit"] is (idx > 0)

    val_resp = client.post(
        "/api/retail/cart/validate",
        headers=cust_h,
        json={"branch_id": 1, "items": [{"product_id": 1, "quantity": 1}]},
    )
    assert val_resp.status_code == 200

    # Verify MongoDB telemetry received all recorded workload events
    summary = client.get("/api/workload/summary").json()
    assert summary["total_queries"] >= 11
    assert summary["access_modes"].get("read", 0) >= 11
    assert summary["cache_hits"] >= 8
    assert summary["cache_misses"] >= 2
    assert "inventory_lookup" in summary["query_types"]
    assert summary["top_branches"][0][0] == 1
    assert summary["top_products"][0][0] == 1
    assert mock_tel.record_event.call_count == summary["total_queries"]

    # Verify HotspotDetector & OptimizationAdvisor react to retail activity
    hotspots = client.get("/api/workload/hotspots").json()
    assert any(h["kind"] == "product" and h["target"] == "product_id=1" for h in hotspots)
    assert any(h["kind"] == "branch" and h["target"] == "branch_id=1" for h in hotspots)

    recs = client.get("/api/workload/recommendations").json()
    codes = {r["code"] for r in recs}
    assert "HOT_PRODUCT_REVIEW" in codes
    assert "HOT_BRANCH_REVIEW" in codes

    # Verify Overview & Cache stats reflect identical live counts
    overview = client.get("/api/overview").json()
    assert overview["workload"]["total_queries"] == summary["total_queries"]
    assert overview["cache"]["hits"] >= 8
    assert overview["cache"]["misses"] >= 2
    assert len(overview["hotspots"]) >= 2


@pytest.fixture
def isolated_retail_conn(tmp_path):
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, MON_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {MON_CFG.source_schema}")
        populate_database(
            GenerationConfig(branches=4, products=6, orders=4, batch_size=4, seed=21, truncate=True),
            conn=conn,
        )
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=MON_SHARDS), cfg=MON_CFG, replace=True, conn=conn)
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_retail_writes_invalidate_cache_and_record_telemetry(isolated_retail_conn, tmp_path):
    """Checkout, order status updates, and inventory updates record write events and cache invalidations."""
    mock_tel = MagicMock(spec=MongoTelemetryStore)
    mock_tel.is_available.return_value = True
    mock_tel.record_event.return_value = True

    svc = NexusService(shard_cfg=MON_CFG, benchmark_dir=tmp_path, telemetry=mock_tel)
    retail = RetailService(svc)

    # Seed cache with branch 1 inventory lookup
    retail.get_admin_branch_inventory(1, conn=isolated_retail_conn)
    before_stats = svc.get_cache_stats()
    assert before_stats.current_size >= 1

    # 1. Inventory update write
    inv_res = retail.update_admin_inventory(
        1,
        1,
        AdminInventoryUpdateRequest(quantity=25, reorder_level=5),
        conn=isolated_retail_conn,
    )
    assert inv_res.invalidated_cache_entries >= 1

    # 2. Checkout write
    chk_res = retail.checkout(
        CheckoutRequest(
            branch_id=1,
            customer_name="Monitor Tester",
            customer_email="monitor@nexus.local",
            payment_method="demo_card",
            items=[CartLineInput(product_id=1, quantity=2)],
        ),
        conn=isolated_retail_conn,
    )
    assert chk_res.order_id >= 1

    # 3. Order status update write
    upd_res = retail.update_admin_order_status(
        chk_res.order_id,
        AdminOrderStatusUpdateRequest(branch_id=1, status="paid"),
        conn=isolated_retail_conn,
    )
    assert upd_res.order.status == "paid"

    summary = svc.get_workload_summary()
    assert summary.access_modes.get("write", 0) == 3
    assert summary.access_modes.get("read", 0) >= 1
    assert "admin_inventory_update" in summary.query_types
    assert "retail_checkout" in summary.query_types
    assert "admin_order_status_update" in summary.query_types
    assert svc.get_cache_stats().invalidations >= 1
    assert mock_tel.record_event.call_count == summary.total_queries


@requires_db
def test_mongodb_offline_graceful_fallback(tmp_path):
    """MongoDB failures increment telemetry_failures without breaking retail reads or dashboard endpoints."""
    failing_tel = MagicMock(spec=MongoTelemetryStore)
    failing_tel.is_available.return_value = False
    failing_tel.last_error = "ServerSelectionTimeoutError"
    failing_tel.record_event.side_effect = RuntimeError("Mongo offline")

    svc = NexusService(benchmark_dir=tmp_path, telemetry=failing_tel)
    client = TestClient(create_app(service=svc))
    cust_tok, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=202, email="offline@nexus.local", full_name="Offline", role="customer")
    )

    resp = client.get(
        "/api/retail/products?branch_id=1&limit=3",
        headers={"Authorization": f"Bearer {cust_tok}"},
    )
    assert resp.status_code == 200

    overview = client.get("/api/overview")
    assert overview.status_code == 200
    body = overview.json()
    assert body["health"]["mongo_ok"] is False
    assert body["workload"]["total_queries"] >= 1
    assert body["workload"]["telemetry_failures"] >= 1
