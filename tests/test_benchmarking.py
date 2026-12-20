"""Unit and isolated integration tests for the benchmarking engine."""

from __future__ import annotations

import json

import psycopg
import pytest

from nexus_db import config
from nexus_db.benchmarking import (
    BenchmarkConfig,
    BenchmarkRunner,
    WorkloadSpec,
    build_report_dict,
    compute_latency_stats,
    format_console_summary,
    save_json_report,
)
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import QueryRequest, ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


def test_latency_percentiles_and_throughput():
    # 1..100 ms -> total = 5050 ms = 5.05s -> QPS = 100 / 5.05 = 19.80
    samples = [float(i) for i in range(1, 101)]
    stats = compute_latency_stats(samples)
    assert stats.samples == 100
    assert stats.min_ms == 1.0
    assert stats.max_ms == 100.0
    assert stats.mean_ms == 50.5
    assert stats.median_ms == 50.5
    assert stats.p95_ms == pytest.approx(95.05, rel=1e-3)
    assert stats.p99_ms == pytest.approx(99.01, rel=1e-3)
    assert stats.throughput_qps == pytest.approx(19.8, rel=1e-2)

    with pytest.raises(ValueError):
        compute_latency_stats([])


def test_report_serialization_and_console_summary(tmp_path):
    cfg = BenchmarkConfig(warmup_runs=1, iterations=3, output_dir=tmp_path)
    spec = WorkloadSpec(
        name="sample_lookup",
        description="Sample",
        request=QueryRequest(query_type="reference_products", limit=5),
    )
    stats = compute_latency_stats([10.0, 20.0, 30.0])
    from nexus_db.benchmarking import EquivalenceCheck, ModeResult

    res = [
        ModeResult(
            mode="baseline",
            workload_name="sample_lookup",
            warmup_runs=1,
            iterations=3,
            success_count=3,
            failure_count=0,
            latency=stats,
            db_queries_executed=3,
        )
    ]
    eq = [EquivalenceCheck("sample_lookup", 5, True, True, "exact match")]
    report = build_report_dict(cfg, [spec], res, eq, postgres_version="PostgreSQL 18", sharding_strategy="hash")
    out = save_json_report(report, tmp_path)
    assert out.exists()
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["configuration"]["iterations"] == 3
    assert any("Low sample count" in w for w in loaded["warnings"])
    text = format_console_summary(loaded)
    assert "sample_lookup" in text


# ---------------- Isolated integration tests (rolled back) ----------------
TEST_SHARDS = ("bm_s1", "bm_s2", "bm_s3", "bm_s4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="bm_src", meta_schema="bm_meta")


@pytest.fixture
def bench_env():
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        populate_database(GenerationConfig(branches=6, products=10, orders=20, batch_size=20, seed=31, truncate=True), conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=TEST_SHARDS), cfg=TEST_CFG, replace=True, conn=conn)
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_runner_warmup_cold_warm_and_equivalence(bench_env):
    cfg = BenchmarkConfig(warmup_runs=2, iterations=4, cache_policy="lru", source_schema=TEST_CFG.source_schema)
    runner = BenchmarkRunner(cfg=cfg, shard_cfg=TEST_CFG)
    workloads = [
        WorkloadSpec(
            name="inv_lookup",
            description="Single branch inventory",
            request=QueryRequest(query_type="inventory_lookup", branch_id=1, limit=5),
        ),
        WorkloadSpec(
            name="prod_agg",
            description="Product aggregation",
            request=QueryRequest(query_type="product_sales_summary", limit=5),
        ),
    ]
    results, checks = runner.run(workloads=workloads, conn=bench_env)

    # Warm-up runs excluded: every mode reports exactly iterations=4 samples
    assert all(r.latency is not None and r.latency.samples == 4 for r in results)

    cold = [r for r in results if r.mode == "optimized_cold"]
    warm = [r for r in results if r.mode == "optimized_warm"]
    assert all(r.cache_hits == 0 and r.cache_misses == 4 for r in cold)
    assert all(r.cache_hits == 4 and r.cache_misses == 0 and r.shard_queries_executed == 0 for r in warm)
    assert all(c.sharded_matches_baseline and c.optimized_matches_baseline for c in checks)


@requires_db
def test_runner_records_errors_without_hiding_them(bench_env):
    cfg = BenchmarkConfig(warmup_runs=0, iterations=2, source_schema=TEST_CFG.source_schema)
    runner = BenchmarkRunner(cfg=cfg, shard_cfg=TEST_CFG)
    bad_spec = WorkloadSpec(
        name="unknown_branch",
        description="Invalid branch_id=9999",
        request=QueryRequest(query_type="orders_search", branch_id=9999, limit=5),
    )
    results, _ = runner.run(workloads=[bad_spec], conn=bench_env)
    sharded = next(r for r in results if r.mode == "sharded")
    assert sharded.failure_count == 2
    assert sharded.success_count == 0
    assert any("UnknownBranchError" in e for e in sharded.errors)
