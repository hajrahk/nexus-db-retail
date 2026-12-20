"""Tests for workload classification, monitoring, hotspot detection, and advisor."""

from __future__ import annotations

import psycopg
import pytest

from nexus_db import config
from nexus_db.caching import CacheConfig, CacheManager
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.optimizer import (
    HotspotConfig,
    HotspotDetector,
    OptimizationAdvisor,
    WorkloadMonitor,
    classify_query,
)
from nexus_db.sharding import QueryRequest, QueryRouter, ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


def test_query_classification_categories():
    assert classify_query(QueryRequest(query_type="inventory_lookup", branch_id=1, product_id=5)) == (
        "point_lookup",
        "read",
    )
    assert classify_query(QueryRequest(query_type="inventory_lookup", branch_id=1)) == ("range_search", "read")
    assert classify_query(QueryRequest(query_type="orders_search")) == ("range_search", "read")
    assert classify_query(QueryRequest(query_type="branch_sales_summary")) == ("aggregation", "read")
    assert classify_query(QueryRequest(query_type="product_sales_summary")) == ("aggregation", "read")
    assert classify_query(QueryRequest(query_type="reference_products")) == ("reference_data", "read")


def test_hotspot_detector_requires_sufficient_observations():
    monitor = WorkloadMonitor()
    req = QueryRequest(query_type="inventory_lookup", branch_id=1, product_id=10)
    for _ in range(5):
        monitor.record(req, duration_ms=10.0, cache_hit=False, shards_contacted=1, selected_shards=("shard_1",))

    detector = HotspotDetector(HotspotConfig(min_total_observations=10))
    assert detector.detect(monitor) == []


def test_hotspot_detection_and_evidence_based_recommendations():
    monitor = WorkloadMonitor()
    hot_req = QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=77)
    other_req = QueryRequest(query_type="orders_search", branch_id=1)
    slow_agg = QueryRequest(query_type="product_sales_summary")

    # 8 repeated hits on branch 9 / product 77 / shard_1
    for _ in range(8):
        monitor.record(
            hot_req,
            duration_ms=12.0,
            cache_hit=False,
            shards_contacted=1,
            selected_shards=("shard_1",),
            per_shard_durations_ms={"shard_1": 12.0},
        )
    # 2 on shard_2, 2 slow aggregations across all 4 shards
    for _ in range(2):
        monitor.record(
            other_req,
            duration_ms=15.0,
            cache_hit=False,
            shards_contacted=1,
            selected_shards=("shard_2",),
            per_shard_durations_ms={"shard_2": 15.0},
        )
        monitor.record(
            slow_agg,
            duration_ms=900.0,
            cache_hit=False,
            shards_contacted=4,
            selected_shards=("shard_1", "shard_2", "shard_3", "shard_4"),
        )

    detector = HotspotDetector(
        HotspotConfig(
            min_total_observations=10,
            min_entity_observations=4,
            entity_share_threshold=0.35,
            shard_skew_ratio=1.5,
            slow_query_avg_ms=500.0,
        )
    )
    findings = detector.detect(monitor)
    kinds = {f.kind for f in findings}
    assert {"product", "branch", "shard", "slow_query_type"}.issubset(kinds)

    advisor = OptimizationAdvisor(detector=detector)
    recs = advisor.recommend(monitor)
    codes = {r.code for r in recs}
    assert "CACHE_REPEATED_READS" in codes
    assert "HOT_PRODUCT_REVIEW" in codes
    assert "OVERLOADED_SHARD" in codes
    assert "SLOW_QUERY_OPTIMIZATION" in codes
    assert all(r.evidence for r in recs)


def test_monitoring_failure_never_breaks_router_or_double_counts():
    class BrokenTelemetry:
        def record_event(self, event):
            raise RuntimeError("telemetry down")

    monitor = WorkloadMonitor(telemetry=BrokenTelemetry())
    req = QueryRequest(query_type="orders_search", branch_id=3)
    monitor.record(req, duration_ms=25.0, cache_hit=False, shards_contacted=1, selected_shards=("shard_3",))
    # Cache hit must NOT increment shard_counts
    monitor.record(req, duration_ms=0.05, cache_hit=True, shards_contacted=1, selected_shards=("shard_3",))

    summary = monitor.get_summary()
    assert summary["total_queries"] == 2
    assert summary["cache_hits"] == 1
    assert summary["shards"]["shard_3"]["queries"] == 1
    assert summary["telemetry_failures"] == 2


# ---------------- Router + Optimizer Integration (rolled back) ----------------
TEST_SHARDS = ("opt_s1", "opt_s2", "opt_s3", "opt_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="opt_src", meta_schema="opt_meta")


@pytest.fixture
def opt_env():
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=6, products=10, orders=20, batch_size=20, seed=5, truncate=True), conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=TEST_SHARDS), cfg=TEST_CFG, replace=True, conn=conn)
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_router_records_cache_miss_hit_and_failure(opt_env):
    cache = CacheManager(CacheConfig(policy="lru", max_size=20))
    monitor = WorkloadMonitor()
    router = QueryRouter(cfg=TEST_CFG, cache=cache, monitor=monitor)

    req = QueryRequest(query_type="orders_search", branch_id=1, limit=5)
    router.execute(req, conn=opt_env)  # miss
    router.execute(req, conn=opt_env)  # hit

    with pytest.raises(ValueError):
        router.execute(QueryRequest(query_type="orders_search", branch_id=9999), conn=opt_env)

    summary = monitor.get_summary()
    assert summary["total_queries"] == 3
    assert summary["cache_hits"] == 1
    assert summary["cache_misses"] == 1
    assert summary["failed_queries"] == 1
