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
        router = QueryRouter(cfg=self.shard_cfg)
        last_rows: list[dict[str, Any]] = []
        for _ in range(self.cfg.warmup_runs):
            router.execute(spec.request, conn=conn)

        latencies: list[float] = []
        errors: list[str] = []
        shard_queries = 0
        for _ in range(self.cfg.iterations):
            t0 = time.perf_counter()
            try:
                res = router.execute(spec.request, conn=conn)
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

    def run(
        self,
        workloads: list[WorkloadSpec] | None = None,
        conn: psycopg.Connection | None = None,
    ) -> tuple[list[ModeResult], list[EquivalenceCheck]]:
        """Execute all workloads across baseline and sharded modes and check equivalence."""
        specs = workloads or default_workloads()

        def _execute(c: psycopg.Connection) -> tuple[list[ModeResult], list[EquivalenceCheck]]:
            results: list[ModeResult] = []
            checks: list[EquivalenceCheck] = []
            for spec in specs:
                base_res, base_rows = self._run_baseline(c, spec)
                shard_res, shard_rows = self._run_sharded(c, spec)
                results.extend([base_res, shard_res])

                sharded_ok = _rows_equal(base_rows, shard_rows)
                checks.append(
                    EquivalenceCheck(
                        workload_name=spec.name,
                        baseline_row_count=len(base_rows),
                        sharded_matches_baseline=sharded_ok,
                        details="exact match" if sharded_ok else "mismatch detected",
                    )
                )
            return results, checks

        if conn is not None:
            return _execute(conn)
        with get_connection() as managed_conn:
            return _execute(managed_conn)
