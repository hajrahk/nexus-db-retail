# NEXUS DB — Workload Monitor, Hotspot Detection & Optimizer

## Overview

`nexus_db/optimizer/` observes live `QueryRouter` traffic, classifies queries, detects statistically supported hotspots, and generates evidence-based optimization recommendations — without ever altering shard placement or failing queries if telemetry is offline.

```
QueryRouter.execute()
   ├── Cache Hit  ──► WorkloadMonitor.record(cache_hit=True, shards=0)
   └── DB Execute ──► WorkloadMonitor.record(cache_hit=False, shards=1 or 4)
                              │
                              ├──► In-memory counters & latency stats
                              ├──► Optional MongoTelemetryStore (graceful fallback)
                              ▼
                     HotspotDetector (min-observation thresholds)
                              │
                              ▼
                     OptimizationAdvisor (evidence-backed recommendations)
```

## Components

1. **Workload Classifier (`classifier.py`):**
   - `point_lookup`: `inventory_lookup` with both `branch_id` and `product_id`.
   - `range_search`: `orders_search` or partial `inventory_lookup`.
   - `aggregation`: `branch_sales_summary`, `product_sales_summary`.
   - `reference_data`: `reference_products`.
2. **Workload Monitor (`monitor.py`):**
   - Tracks counts, averages, and max latency per `query_type`, per category, and per shard (counting DB executions only, never double-counting cache hits).
   - Tracks `branch_id` and `product_id` access frequencies and repeated uncached query signatures.
3. **Hotspot Detector (`detector.py`):**
   - Enforces `min_total_observations` (default `10`) and `min_entity_observations` (default `4`) so noise is never flagged as a hotspot.
   - Flags hot products/branches (`>= 35%` share), overloaded shards (`>= 1.6x` average shard DB queries), and slow query types (`avg_db_ms >= 500 ms`).
4. **Optimization Advisor (`advisor.py`):**
   - Recommends caching repeated uncached reads, reviewing low cache hit ratios, caching hot product/branch lookups, investigating skewed shards, and caching slow aggregations — each with an `evidence` dictionary.
   - Read-only: never performs automatic shard migration.
5. **Optional MongoDB Telemetry (`telemetry.py`):**
   - Stores `WorkloadEvent` documents in `MONGO_DB.workload_events` using `MONGO_URI` from `.env`.
   - Fails gracefully (`timeout_ms=1500`) if MongoDB is unavailable.

## Running the Demo
```powershell
.\.venv\Scripts\python.exe -m scripts.demo_workload
```
If MongoDB is not installed locally, install MongoDB Community Server (listening on `localhost:27017`) or set `MONGO_URI` in `.env`; the demo and tests still run normally without it.
