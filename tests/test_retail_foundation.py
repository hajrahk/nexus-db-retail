"""Tests for NEXUS Retail foundation endpoints and role-based authorization."""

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
def retail_client(tmp_path):
    mock_telemetry = MagicMock()
    mock_telemetry.is_available.return_value = False
    mock_telemetry.last_error = "ServerSelectionTimeoutError"
    mock_telemetry.record_event.return_value = False
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_telemetry)
    return TestClient(create_app(service=svc)), svc


def test_retail_protected_routes_require_bearer_token(retail_client):
    client, _ = retail_client
    assert client.get("/api/retail/auth/me").status_code == 401
    assert client.get("/api/retail/shop/overview").status_code == 401
    assert client.get("/api/retail/admin/overview").status_code == 401


def test_retail_customer_cannot_access_admin_overview(retail_client):
    client, svc = retail_client
    cust_token, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=10, email="cust@example.com", full_name="Cust", role="customer")
    )
    denied = client.get(
        "/api/retail/admin/overview",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert denied.status_code == 403


@requires_db
def test_retail_status_branches_and_admin_overview_live(retail_client):
    client, svc = retail_client

    status_resp = client.get("/api/retail/status")
    assert status_resp.status_code == 200
    sdata = status_resp.json()
    assert sdata["module"] == "nexus_retail"
    assert sdata["authenticated"] is False
    assert sdata["postgres_ok"] is True
    assert sdata["branches_count"] == 50
    assert sdata["products_count"] == 1000
    assert svc.monitor.get_summary()["total_queries"] >= 1

    branches_resp = client.get("/api/retail/branches")
    assert branches_resp.status_code == 200
    assert 0 < len(branches_resp.json()) <= 50

    admin_token, _ = svc.retail_auth.tokens.create_token(
        AuthUser(user_id=1, email="admin@example.com", full_name="Admin", role="admin")
    )
    admin_resp = client.get(
        "/api/retail/admin/overview",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_resp.status_code == 200
    assert admin_resp.json()["role"] == "admin"
    assert admin_resp.json()["total_branches"] == 50
