"""Tests for optional MongoDB telemetry (uses mocks; no live MongoDB required)."""

from __future__ import annotations

from unittest.mock import MagicMock

from pymongo.errors import ServerSelectionTimeoutError

from nexus_db.optimizer import MongoTelemetryStore, WorkloadEvent, WorkloadMonitor


def test_mongo_telemetry_records_and_queries_with_mock_client():
    mock_coll = MagicMock()
    mock_coll.count_documents.return_value = 1
    mock_cursor = MagicMock()
    mock_cursor.sort.return_value.limit.return_value = [{"query_type": "orders_search"}]
    mock_coll.find.return_value = mock_cursor

    mock_db = MagicMock()
    mock_db.__getitem__.return_value = mock_coll
    mock_client = MagicMock()
    mock_client.__getitem__.return_value = mock_db

    store = MongoTelemetryStore(client=mock_client)
    assert store.is_available() is True

    event = WorkloadEvent(
        query_type="orders_search",
        category="range_search",
        access_mode="read",
        duration_ms=14.2,
        cache_hit=False,
        shards_contacted=1,
        selected_shards=("shard_1",),
        branch_id=9,
    )
    assert store.record_event(event) is True
    mock_coll.insert_one.assert_called_once()
    assert store.count_events() == 1
    assert store.fetch_recent(limit=5) == [{"query_type": "orders_search"}]


def test_mongo_telemetry_degrades_gracefully_when_unavailable():
    mock_client = MagicMock()
    mock_client.admin.command.side_effect = ServerSelectionTimeoutError("timeout")
    mock_coll = MagicMock()
    mock_coll.insert_one.side_effect = ServerSelectionTimeoutError("timeout")
    mock_coll.count_documents.side_effect = ServerSelectionTimeoutError("timeout")
    mock_coll.find.side_effect = ServerSelectionTimeoutError("timeout")
    mock_client.__getitem__.return_value.__getitem__.return_value = mock_coll

    store = MongoTelemetryStore(client=mock_client)
    assert store.is_available() is False
    assert store.last_error == "ServerSelectionTimeoutError"

    monitor = WorkloadMonitor(telemetry=store)
    from nexus_db.sharding import QueryRequest

    # Must not raise even though MongoDB failed
    monitor.record(
        QueryRequest(query_type="reference_products"),
        duration_ms=2.0,
        cache_hit=False,
        shards_contacted=1,
        selected_shards=("shard_1",),
    )
    assert monitor.telemetry_failures == 1
    assert store.count_events() == 0
    assert store.fetch_recent() == []
