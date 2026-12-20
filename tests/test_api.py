"""FastAPI endpoint, validation, integration, and error-handling tests."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.database.connection import check_connection

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


@pytest.fixture
def isolated_service(tmp_path):
    """Service with isolated benchmark directory and mocked offline MongoDB for unit tests."""
    mock_telemetry = MagicMock()
    mock_telemetry.is_available.return_value = False
    mock_telemetry.last_error = "ServerSelectionTimeoutError"
    mock_telemetry.record_event.return_value = False
    return NexusService(benchmark_dir=tmp_path, telemetry=mock_telemetry)


def test_health_when_db_unavailable_never_leaks_password(isolated_service):
    app = create_app(service=isolated_service)
    client = TestClient(app)

    with patch("nexus_db.api.services.nexus_service.check_connection", return_value=(False, "ConnectionTimeout: timeout")):
        resp = client.get("/api/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["postgres_ok"] is False
    assert data["mongo_ok"] is False
    if config.postgres.password:
        assert config.postgres.password not in json.dumps(data)


def test_query_validation_rejects_arbitrary_sql_or_bad_inputs(isolated_service):
    app = create_app(service=isolated_service)
    client = TestClient(app)

    # Unsupported query_type -> 422
    r1 = client.post("/api/query/execute", json={"query_type": "DROP TABLE orders"})
    assert r1.status_code == 422

    # Invalid sort_by -> 400
    r2 = client.post("/api/query/execute", json={"query_type": "orders_search", "sort_by": "1; DROP TABLE orders"})
    assert r2.status_code == 400


def test_benchmark_report_retrieval_and_path_safety(isolated_service, tmp_path):
    sample_report = {
        "generated_at": "2026-12-08T10:00:00Z",
        "environment": {"sharding_strategy": "hash"},
        "configuration": {"iterations": 3, "warmup_runs": 1},
        "equivalence_checks": [{"sharded_matches_baseline": True}],
        "results": [],
    }
    (tmp_path / "benchmark_20261208T100000Z.json").write_text(json.dumps(sample_report), encoding="utf-8")

    app = create_app(service=isolated_service)
    client = TestClient(app)

    lst = client.get("/api/benchmarks")
    assert lst.status_code == 200
    assert len(lst.json()) == 1
    assert lst.json()[0]["report_id"] == "benchmark_20261208T100000Z"

    one = client.get("/api/benchmarks/benchmark_20261208T100000Z")
    assert one.status_code == 200
    assert one.json()["environment"]["sharding_strategy"] == "hash"

    missing = client.get("/api/benchmarks/benchmark_missing")
    assert missing.status_code == 404

    bad_id = client.get("/api/benchmarks/..%2Fsecret")
    assert bad_id.status_code in (400, 404)


def test_workload_endpoints_return_valid_shapes(isolated_service):
    app = create_app(service=isolated_service)
    client = TestClient(app)

    assert client.get("/api/workload/summary").status_code == 200
    assert client.get("/api/workload/hotspots").status_code == 200
    assert client.get("/api/workload/recommendations").status_code == 200


@requires_db
def test_live_query_execute_and_sharding_endpoints(isolated_service):
    app = create_app(service=isolated_service)
    client = TestClient(app)

    health = client.get("/api/health").json()
    assert health["postgres_ok"] is True

    stats = client.get("/api/sharding/stats")
    assert stats.status_code == 200
    assert set(stats.json()["shards"].keys()) == {"shard_1", "shard_2", "shard_3", "shard_4"}

    placement = client.get("/api/sharding/placement")
    assert placement.status_code == 200
    assert placement.json()["total_branches"] == 50

    # Single-shard query
    q1 = client.post("/api/query/execute", json={"query_type": "inventory_lookup", "branch_id": 14, "limit": 3})
    assert q1.status_code == 200
    assert q1.json()["explanation"]["execution_mode"] == "single_shard"
    assert q1.json()["explanation"]["shards_contacted"] == 1

    # Unknown branch -> 400
    q_bad = client.post("/api/query/execute", json={"query_type": "orders_search", "branch_id": 9999})
    assert q_bad.status_code == 400


@requires_db
def test_full_e2e_api_workflow(isolated_service):
    """Verify full E2E sequence: overview, scatter-gather, workload, benchmarks."""
    app = create_app(service=isolated_service)
    client = TestClient(app)

    # 1. Overview
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    assert ov.json()["health"]["postgres_ok"] is True

    # 2. Cross-shard scatter-gather query
    scatter1 = client.post(
        "/api/query/execute",
        json={"query_type": "branch_sales_summary", "sort_by": "total_revenue", "limit": 5},
    )
    assert scatter1.status_code == 200
    assert scatter1.json()["explanation"]["execution_mode"] == "scatter_gather"
    assert scatter1.json()["explanation"]["shards_contacted"] == 4

    # 3. Workload summary, hotspots, recommendations
    ws = client.get("/api/workload/summary").json()
    assert ws["total_queries"] >= 1
    assert client.get("/api/workload/hotspots").status_code == 200
    assert client.get("/api/workload/recommendations").status_code == 200

    # 4. Benchmarks list (isolated tmp_path empty is valid [])
    assert client.get("/api/benchmarks").status_code == 200
