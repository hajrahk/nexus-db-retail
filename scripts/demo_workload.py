"""Demonstrate workload monitoring, hotspot detection, recommendations, and MongoDB telemetry.

Usage:
    .venv\\Scripts\\python.exe -m scripts.demo_workload
"""

from __future__ import annotations

import sys

from nexus_db.caching import CacheConfig, CacheManager
from nexus_db.database import check_connection
from nexus_db.optimizer import (
    HotspotConfig,
    HotspotDetector,
    MongoTelemetryStore,
    OptimizationAdvisor,
    WorkloadMonitor,
)
from nexus_db.sharding import QueryRequest, QueryRouter


def main() -> int:
    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1
    print(f"PostgreSQL: {msg.split(',')[0]}")

    telemetry = MongoTelemetryStore()
    mongo_up = telemetry.is_available()
    print(f"MongoDB telemetry: {'connected' if mongo_up else f'unavailable ({telemetry.last_error}) - continuing in-memory'}")

    cache = CacheManager(CacheConfig(policy="adaptive", max_size=50, default_ttl_seconds=60.0))
    monitor = WorkloadMonitor(telemetry=telemetry if mongo_up else None)
    router = QueryRouter(cache=cache, monitor=monitor)

    # Representative mixed workload:
    # - Hot branch_id=9 / product_id=677 point lookups (with some cache bypasses to simulate uncached load)
    # - Reference & search queries
    # - Scatter-gather aggregation
    workload: list[tuple[QueryRequest, bool]] = [
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=677, limit=5), False),
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=677, limit=5), False),
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=677, limit=5), False),
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=677, limit=5), True),
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=677, limit=5), True),
        (QueryRequest(query_type="inventory_lookup", branch_id=9, product_id=551, limit=5), True),
        (QueryRequest(query_type="orders_search", branch_id=9, status="delivered", limit=5), True),
        (QueryRequest(query_type="orders_search", branch_id=14, status="paid", limit=5), True),
        (QueryRequest(query_type="orders_search", branch_id=3, limit=5), True),
        (QueryRequest(query_type="reference_products", category="Electronics", limit=5), True),
        (QueryRequest(query_type="branch_sales_summary", limit=5), True),
        (QueryRequest(query_type="product_sales_summary", limit=5), True),
        (QueryRequest(query_type="product_sales_summary", limit=5), True),
    ]

    for req, use_cache in workload:
        router.execute(req, use_cache=use_cache)

    summary = monitor.get_summary()
    print("\n=== Workload Summary ===")
    print(f"  Total queries : {summary['total_queries']}")
    print(f"  Cache hits    : {summary['cache_hits']} | Misses/bypassed DB: {summary['cache_misses']}")
    print(f"  Categories    : {summary['categories']}")
    print(f"  Access modes  : {summary['access_modes']}")
    print(f"  Top branches  : {summary['top_branches']}")
    print(f"  Top products  : {summary['top_products']}")
    print("  By query type :")
    for qt, stats in summary["query_types"].items():
        print(f"    {qt:<22} count={stats['count']} db={stats['db_count']} hits={stats['cache_hits']} avg_db_ms={stats['avg_db_ms']}")
    print("  By shard (DB) :")
    for shard, sdata in summary["shards"].items():
        print(f"    {shard:<10} queries={sdata['queries']} total_ms={sdata['total_ms']}")

    detector = HotspotDetector(HotspotConfig(min_total_observations=10, min_entity_observations=4))
    findings = detector.detect(monitor)
    print(f"\n=== Detected Hotspots ({len(findings)}) ===")
    if not findings:
        print("  None met the observation thresholds.")
    for f in findings:
        print(f"  [{f.kind}] {f.target}: {f.reason}")

    advisor = OptimizationAdvisor(detector=detector)
    recs = advisor.recommend(monitor, cache=cache)
    print(f"\n=== Optimization Recommendations ({len(recs)}) ===")
    for r in recs:
        print(f"  [{r.priority.upper()}] {r.code}: {r.title}")
        print(f"    Action  : {r.action}")
        print(f"    Evidence: {r.evidence}")

    if mongo_up:
        print(f"\nMongoDB workload_events count: {telemetry.count_events()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
