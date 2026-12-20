# NEXUS DB — Benchmarking Framework

## Overview

`nexus_db/benchmarking/` compares four execution modes across five representative retail workloads using the exact same filters, sorting, pagination, and result semantics:

1. **Baseline (`baseline`):** Executes equivalent SQL directly against the unsharded `public` tables (no `QueryRouter`, no `CacheManager`).
2. **Sharded (`sharded`):** Executes via `QueryRouter` across `shard_1`..`shard_4` with caching disabled (`use_cache=False`).
3. **Optimized Cold (`optimized_cold`):** Executes via `QueryRouter` with `CacheManager` enabled, clearing the cache before each measured iteration to isolate cache-miss overhead.
4. **Optimized Warm (`optimized_warm`):** Primes the cache once, then measures repeated cache-hit retrieval (`0` shard queries executed).

## Workloads
- `inventory_point_lookup`: Single-branch, single-product stock lookup.
- `orders_search_branch`: Recent delivered orders for one branch.
- `branch_sales_summary`: Per-branch order count and revenue across all shards.
- `product_sales_summary`: Cross-shard product revenue re-aggregation.
- `reference_products`: Replicated `products` catalog lookup.

## Metrics & Fairness
- **Warm-up exclusion:** Configurable `--warmup` runs warm PostgreSQL buffers before timing begins and are excluded from reported latency samples.
- **Metrics:** `samples`, `mean_ms`, `median_ms`, `min_ms`, `max_ms`, `p95_ms`, `p99_ms`, `throughput_qps`, `cache_hit_ratio`, `shard_queries_executed`, `success_count`, and `failure_count`.
- **Equivalence verification:** Every run verifies that `sharded`, `optimized_cold`, and `optimized_warm` return the exact same rows as `baseline`.
- **Reports:** Saved as timestamped JSON files under `data/benchmarks/` (git-ignored) alongside a formatted console summary.

## Running Benchmarks
```powershell
.\.venv\Scripts\python.exe -m scripts.run_benchmarks --warmup 2 --iterations 5
```

## Limitations
- Logical shards live in one PostgreSQL instance, so `sharded` and `baseline` share the same server CPU, memory, and buffer pool.
- Small iteration counts (e.g., `5`) are suitable for quick verification; use larger `--iterations` for stable tail-latency (`p95`/`p99`) analysis.
