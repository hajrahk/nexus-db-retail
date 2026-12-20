"""Tests for NEXUS Retail product catalog, search, filtering, pagination, branch stock, and auth."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient
import pytest

from nexus_db.api.main import create_app
from nexus_db.api.retail.auth import AuthUser
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.database.connection import check_connection

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


@pytest.fixture
def catalog_env(tmp_path):
    mock_telemetry = MagicMock()
    mock_telemetry.is_available.return_value = False
    mock_telemetry.last_error = "ServerSelectionTimeoutError"
    mock_telemetry.record_event.return_value = False
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_telemetry)
    client = TestClient(create_app(service=svc))
    token, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=5, email="shopper@nexus.local", full_name="Shopper", role="customer")
    )
    return client, svc, {"Authorization": f"Bearer {token}"}


def test_catalog_endpoints_require_authentication(catalog_env):
    client, _, _ = catalog_env
    assert client.get("/api/retail/products").status_code == 401
    assert client.get("/api/retail/products/1").status_code == 401


@requires_db
def test_catalog_search_filter_sort_pagination_and_caching(catalog_env):
    client, svc, headers = catalog_env

    # 1. Search by SKU
    s_resp = client.get("/api/retail/products?search=SKU-000010", headers=headers)
    assert s_resp.status_code == 200
    s_data = s_resp.json()
    assert s_data["total"] == 1
    assert s_data["items"][0]["sku"] == "SKU-000010"

    # 2. Category filter + sorting + pagination
    p1 = client.get(
        "/api/retail/products?category=Electronics&sort_by=unit_price&sort_desc=true&limit=5&offset=0",
        headers=headers,
    )
    assert p1.status_code == 200
    d1 = p1.json()
    assert len(d1["items"]) == 5
    prices = [item["unit_price"] for item in d1["items"]]
    assert prices == sorted(prices, reverse=True)
    assert all(item["category"] == "Electronics" for item in d1["items"])

    p2 = client.get(
        "/api/retail/products?category=Electronics&sort_by=unit_price&sort_desc=true&limit=5&offset=5",
        headers=headers,
    )
    assert p2.status_code == 200
    ids1 = {i["product_id"] for i in d1["items"]}
    ids2 = {i["product_id"] for i in p2.json()["items"]}
    assert ids1.isdisjoint(ids2)

    # 3. Branch availability + cache hit on repeat
    b1 = client.get("/api/retail/products?branch_id=14&limit=4", headers=headers)
    assert b1.status_code == 200
    b1_data = b1.json()
    assert b1_data["routing"]["cache_hit"] is False
    assert b1_data["routing"]["shards_contacted"] == 1
    assert all(i["branch_id"] == 14 and i["quantity"] is not None for i in b1_data["items"])

    b2 = client.get("/api/retail/products?branch_id=14&limit=4", headers=headers)
    assert b2.status_code == 200
    assert b2.json()["routing"]["cache_hit"] is True
    assert b2.json()["routing"]["shards_contacted"] == 0

    # 4. Product detail & 404
    det = client.get("/api/retail/products/1?branch_id=14", headers=headers)
    assert det.status_code == 200
    assert det.json()["product"]["product_id"] == 1
    assert det.json()["product"]["quantity"] is not None

    missing = client.get("/api/retail/products/999999?branch_id=14", headers=headers)
    assert missing.status_code == 404

    # 5. WorkloadMonitor recorded catalog traffic
    assert svc.monitor.get_summary()["total_queries"] >= 5
