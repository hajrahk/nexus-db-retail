"""Benchmark runner comparing baseline, sharded, and cached execution modes."""

from __future__ import annotations

import time
from typing import Any

import psycopg

from nexus_db.benchmarking.models import (
    BenchmarkConfig,
    EquivalenceCheck,
    ModeResult,
    WorkloadSpec,
)
from nexus_db.benchmarking.scenarios import default_workloads, execute_baseline_query
from nexus_db.benchmarking.statistics import compute_latency_stats
from nexus_db.caching import CacheConfig, CacheManager
from nexus_db.database.connection import get_connection
from nexus_db.sharding import QueryRouter, ShardConfig


def _rows_equal(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
    return a == b


class BenchmarkRunner:
    """Runs fair, repeatable comparisons across baseline, sharded, and cached modes."""

    def __init__(
        self,
        cfg: BenchmarkConfig | None = None,
        shard_cfg: ShardConfig | None = None,
    ) -> None:
        self.cfg = cfg or BenchmarkConfig()
        self.shard_cfg = shard_cfg or ShardConfig()

    def _run_baseline(self, conn: psycopg.Connection, spec: WorkloadSpec) -> tuple[ModeResult, list[dict[str, Any]]]:
        last_rows: list[dict[str, Any]] = []
        for _ in range(self.cfg.warmup_runs):
            execute_baseline_query(conn, spec.request, source_schema=self.cfg.source_schema)

        latencies: list[float] = []
        errors: list[str] = []
        for _ in range(self.cfg.iterations):
            t0 = time.perf_counter()
            try:
                last_rows = execute_baseline_query(conn, spec.request, source_schema=self.cfg.source_schema)
                latencies.append((time.perf_counter() - t0) * 1000.0)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")

        result = ModeResult(
            mode="baseline",
            workload_name=spec.name,
            warmup_runs=self.cfg.warmup_runs,
            iterations=self.cfg.iterations,
            success_count=len(latencies),
            failure_count=len(errors),
            errors=errors,
            latency=compute_latency_stats(latencies) if latencies else None,
            shard_queries_executed=0,
            db_queries_executed=len(latencies),
        )
        return result, last_rows

    def _run_sharded(self, conn: psycopg.Connection, spec: WorkloadSpec) -> tuple[ModeResult, list[dict[str, Any]]]:
        router = QueryRouter(cfg=self.shard_cfg, cache=None)
        last_rows: list[dict[str, Any]] = []
        for _ in range(self.cfg.warmup_runs):
            router.execute(spec.request, conn=conn, use_cache=False)

        latencies: list[float] = []
        errors: list[str] = []
        shard_queries = 0
        for _ in range(self.cfg.iterations):
            t0 = time.perf_counter()
            try:
                res = router.execute(spec.request, conn=conn, use_cache=False)
                latencies.append((time.perf_counter() - t0) * 1000.0)
                shard_queries += res.explanation.shards_contacted
                last_rows = res.rows
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")

        result = ModeResult(
            mode="sharded",
            workload_name=spec.name,
            warmup_runs=self.cfg.warmup_runs,
            iterations=self.cfg.iterations,
            success_count=len(latencies),
            failure_count=len(errors),
            errors=errors,
            latency=compute_latency_stats(latencies) if latencies else None,
            shard_queries_executed=shard_queries,
            db_queries_executed=len(latencies),
        )
        return result, last_rows

    def _run_optimized_cold(
        self,
        conn: psycopg.Connection,
        spec: WorkloadSpec,
    ) -> tuple[ModeResult, list[dict[str, Any]]]:
        cache = CacheManager(
            CacheConfig(
                enabled=True,
                policy=self.cfg.cache_policy,
                max_size=self.cfg.cache_max_size,
                default_ttl_seconds=self.cfg.cache_ttl_seconds,
            )
        )
        router = QueryRouter(cfg=self.shard_cfg, cache=cache)
        last_rows: list[dict[str, Any]] = []

        # Warm up DB buffer pool without polluting cache
        for _ in range(self.cfg.warmup_runs):
            router.execute(spec.request, conn=conn, use_cache=False)

        latencies: list[float] = []
        errors: list[str] = []
        shard_queries = 0
        for _ in range(self.cfg.iterations):
            cache.clear()
            t0 = time.perf_counter()
            try:
                res = router.execute(spec.request, conn=conn, use_cache=True)
                latencies.append((time.perf_counter() - t0) * 1000.0)
                shard_queries += res.explanation.shards_contacted
                last_rows = res.rows
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{type(exc).__name__}: {exc}")

        stats = cache.get_stats()
        result = ModeResult(
            mode="optimized_cold",
            workload_name=spec.name,
            warmup_runs=self.cfg.warmup_runs,
            iterations=self.cfg.iterations,
            success_count=len(latencies),
            failure_count=len(errors),
            errors=errors,
            latency=compute_latency_stats(latencies) if latencies else None,
            shard_queries_executed=shard_queries,
            db_queries_executed=stats.misses,
            cache_hits=stats.hits,
            cache_misses=stats.misses,
            cache_hit_ratio=stats.hit_ratio,
        )
        return result, last_rows

    def _run_optimized_warm(
        self,
        conn: psycopg.Connection,
        spec: WorkloadSpec,
    ) -> tuple[ModeResult, list[dict[str, Any]]]:
        cache = CacheManager(
            CacheConfig(
                enabled=True,
                policy=self.cfg.cache_policy,
                max_size=self.cfg.cache_max_size,
                default_ttl_seconds=self.cfg.cache_ttl_seconds,
            )
        )
        router = QueryRouter(cfg=self.shard_cfg, cache=cache)
        last_rows: list[dict[str, Any]] = []

        # Prime the cache before measured iterations (excluded from warm stats)
        prime_ok = False
        try:
            router.execute(spec.request, conn=conn, use_cache=True)
            prime_ok = True
        except Exception as exc:  # noqa: BLE001
            return (
                ModeResult(
                    mode="optimized_warm",
                    workload_name=spec.name,
                    warmup_runs=1,
                    iterations=self.cfg.iterations,
                    success_count=0,
                    failure_count=self.cfg.iterations,
                    errors=[f"{type(exc).__name__}: {exc}"],
                ),
                last_rows,
            )

        hits_before = cache.get_stats().hits
        latencies: list[float] = []
        errors: list[str] = []
        shard_queries = 0
        if prime_ok:
            for _ in range(self.cfg.iterations):
                t0 = time.perf_counter()
                try:
                    res = router.execute(spec.request, conn=conn, use_cache=True)
                    latencies.append((time.perf_counter() - t0) * 1000.0)
                    shard_queries += res.explanation.shards_contacted
                    last_rows = res.rows
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{type(exc).__name__}: {exc}")

        stats = cache.get_stats()
        warm_hits = stats.hits - hits_before
        result = ModeResult(
            mode="optimized_warm",
            workload_name=spec.name,
            warmup_runs=1,
            iterations=self.cfg.iterations,
            success_count=len(latencies),
            failure_count=len(errors),
            errors=errors,
            latency=compute_latency_stats(latencies) if latencies else None,
            shard_queries_executed=shard_queries,
            db_queries_executed=0,
            cache_hits=warm_hits,
            cache_misses=0,
            cache_hit_ratio=round(warm_hits / len(latencies), 4) if latencies else 0.0,
        )
        return result, last_rows

    def run(
        self,
        workloads: list[WorkloadSpec] | None = None,
        conn: psycopg.Connection | None = None,
    ) -> tuple[list[ModeResult], list[EquivalenceCheck]]:
        """Execute all workloads across all 4 modes and check result equivalence."""
        specs = workloads or default_workloads()

        def _execute(c: psycopg.Connection) -> tuple[list[ModeResult], list[EquivalenceCheck]]:
            results: list[ModeResult] = []
            checks: list[EquivalenceCheck] = []
            for spec in specs:
                base_res, base_rows = self._run_baseline(c, spec)
                shard_res, shard_rows = self._run_sharded(c, spec)
                cold_res, cold_rows = self._run_optimized_cold(c, spec)
                warm_res, warm_rows = self._run_optimized_warm(c, spec)
                results.extend([base_res, shard_res, cold_res, warm_res])

                sharded_ok = _rows_equal(base_rows, shard_rows)
                opt_ok = _rows_equal(base_rows, cold_rows) and _rows_equal(base_rows, warm_rows)
                checks.append(
                    EquivalenceCheck(
                        workload_name=spec.name,
                        baseline_row_count=len(base_rows),
                        sharded_matches_baseline=sharded_ok,
                        optimized_matches_baseline=opt_ok,
                        details="exact match" if (sharded_ok and opt_ok) else "mismatch detected",
                    )
                )
            return results, checks

        if conn is not None:
            return _execute(conn)
        with get_connection() as managed_conn:
            return _execute(managed_conn)
