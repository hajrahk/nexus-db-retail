"""Central service coordinating sharding, routing, caching, optimizer, and benchmarks."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from nexus_db import config as root_config
from nexus_db.api.retail.auth import RetailAuthService
from nexus_db.api.schemas import (
    BenchmarkReportSummary,
    BenchmarkRunRequest,
    BranchPlacementItem,
    CacheActionResponse,
    CacheConfigSchema,
    CacheInvalidateRequest,
    CachePolicyUpdateRequest,
    CacheStatsSchema,
    HealthResponse,
    HotspotFindingSchema,
    OverviewResponse,
    QueryExecuteRequest,
    QueryExecuteResponse,
    RecommendationSchema,
    RoutingExplanationSchema,
    ShardingPlacementResponse,
    ShardingStatsResponse,
    WorkloadSummaryResponse,
)
from nexus_db.benchmarking import (
    BenchmarkConfig,
    BenchmarkRunner,
    build_report_dict,
    default_workloads,
    save_json_report,
)
from nexus_db.caching import CacheConfig, CacheManager
from nexus_db.database.connection import check_connection, get_connection
from nexus_db.optimizer import (
    HotspotConfig,
    HotspotDetector,
    MongoTelemetryStore,
    OptimizationAdvisor,
    WorkloadMonitor,
)
from nexus_db.sharding import QueryRequest, QueryRouter, ShardConfig, get_shard_stats
from nexus_db.sharding.metadata import load_active_placement_map, load_placement

_SAFE_REPORT_ID = re.compile(r"^[A-Za-z0-9_.-]+$")


class NexusService:
    """Thread-safe-enough local academic service holding shared engine managers."""

    def __init__(
        self,
        shard_cfg: ShardConfig | None = None,
        benchmark_dir: Path | None = None,
        telemetry: MongoTelemetryStore | None = None,
    ) -> None:
        self.shard_cfg = shard_cfg or ShardConfig()
        self.benchmark_dir = benchmark_dir or (root_config.BASE_DIR / "data" / "benchmarks")
        self.cache = CacheManager(CacheConfig(policy="adaptive"))
        self.telemetry = telemetry or MongoTelemetryStore()
        self.monitor = WorkloadMonitor(telemetry=self.telemetry)
        self.detector = HotspotDetector(HotspotConfig())
        self.advisor = OptimizationAdvisor(detector=self.detector)
        self.router = QueryRouter(cfg=self.shard_cfg, cache=self.cache, monitor=self.monitor)
        self.retail_auth = RetailAuthService()

    # ---------------- System & Health ----------------
    def get_health(self) -> HealthResponse:
        pg_ok, pg_msg = check_connection()
        safe_pg_msg = pg_msg.split(",")[0] if pg_ok else pg_msg.split(":")[0]
        mongo_ok = self.telemetry.is_available()

        active_strategy: str | None = None
        if pg_ok:
            try:
                with get_connection() as conn:
                    active_strategy, _ = load_active_placement_map(conn, self.shard_cfg)
            except Exception:  # noqa: BLE001
                active_strategy = None

        return HealthResponse(
            status="ok" if pg_ok else "degraded",
            postgres_ok=pg_ok,
            postgres_summary=root_config.postgres.safe_summary(),
            postgres_message=safe_pg_msg,
            mongo_ok=mongo_ok,
            mongo_db=root_config.mongo.dbname,
            mongo_error=None if mongo_ok else self.telemetry.last_error,
            active_strategy=active_strategy,
        )

    def get_overview(self) -> OverviewResponse:
        health = self.get_health()
        sharding: ShardingStatsResponse | None = None
        if health.postgres_ok:
            try:
                sharding = self.get_sharding_stats()
            except Exception:  # noqa: BLE001
                sharding = None

        reports = self.list_benchmarks()
        latest_bench = self.get_benchmark(reports[0].report_id) if reports else None

        return OverviewResponse(
            health=health,
            sharding=sharding,
            cache=self.get_cache_stats(),
            workload=self.get_workload_summary(),
            hotspots=self.get_workload_hotspots(),
            latest_benchmark=latest_bench,
        )

    # ---------------- Sharding & Query Routing ----------------
    def get_sharding_stats(self) -> ShardingStatsResponse:
        with get_connection() as conn:
            strategy_name, _ = load_active_placement_map(conn, self.shard_cfg)
            raw = get_shard_stats(cfg=self.shard_cfg, conn=conn)
        return ShardingStatsResponse(
            active_strategy=strategy_name,
            source=raw["source"],  # type: ignore[arg-type]
            shards=raw["shards"],  # type: ignore[arg-type]
        )

    def get_sharding_placement(self) -> ShardingPlacementResponse:
        with get_connection() as conn:
            strategy_name, _ = load_active_placement_map(conn, self.shard_cfg)
            rows = load_placement(conn, self.shard_cfg)

        by_shard: dict[str, list[int]] = {s: [] for s in self.shard_cfg.shard_names}
        items: list[BranchPlacementItem] = []
        for r in rows:
            bid = int(r["branch_id"])
            sname = str(r["shard_name"])
            strat = str(r["strategy"])
            by_shard.setdefault(sname, []).append(bid)
            items.append(BranchPlacementItem(branch_id=bid, shard_name=sname, strategy=strat))

        return ShardingPlacementResponse(
            active_strategy=strategy_name,
            total_branches=len(items),
            by_shard=by_shard,
            placements=items,
        )

    def execute_query(self, payload: QueryExecuteRequest) -> QueryExecuteResponse:
        req = QueryRequest(
            query_type=payload.query_type,
            branch_id=payload.branch_id,
            product_id=payload.product_id,
            category=payload.category,
            status=payload.status,
            low_stock_only=payload.low_stock_only,
            date_from=payload.date_from,
            date_to=payload.date_to,
            sort_by=payload.sort_by,
            sort_desc=payload.sort_desc,
            limit=payload.limit,
            offset=payload.offset,
        )
        res = self.router.execute(req, use_cache=payload.use_cache)
        exp = res.explanation
        return QueryExecuteResponse(
            rows=res.rows,
            total_merged_rows=res.total_merged_rows,
            explanation=RoutingExplanationSchema(
                query_type=exp.query_type,
                intent=exp.intent,
                execution_mode=exp.execution_mode,
                routing_strategy=exp.routing_strategy,
                selected_shards=list(exp.selected_shards),
                shards_contacted=exp.shards_contacted,
                reason=exp.reason,
                duration_ms=exp.duration_ms,
                per_shard_durations_ms=exp.per_shard_durations_ms,
                cache_hit=exp.cache_hit,
            ),
        )

    # ---------------- Caching ----------------
    def get_cache_config(self) -> CacheConfigSchema:
        return CacheConfigSchema(**asdict(self.cache.config))

    def get_cache_stats(self) -> CacheStatsSchema:
        return CacheStatsSchema(**self.cache.get_stats().to_dict())

    def update_cache_policy(self, payload: CachePolicyUpdateRequest) -> CacheActionResponse:
        old = self.cache.config
        new_cfg = CacheConfig(
            enabled=payload.enabled if payload.enabled is not None else old.enabled,
            policy=payload.policy if payload.policy is not None else old.policy,
            max_size=payload.max_size if payload.max_size is not None else old.max_size,
            default_ttl_seconds=(
                payload.default_ttl_seconds
                if payload.default_ttl_seconds is not None
                else old.default_ttl_seconds
            ),
            adaptive_window=old.adaptive_window,
            adaptive_switch_threshold=old.adaptive_switch_threshold,
        )
        previous_size = self.cache.get_stats().current_size
        self.cache = CacheManager(new_cfg)
        self.router.cache = self.cache
        return CacheActionResponse(
            removed_entries=previous_size,
            config=self.get_cache_config(),
            stats=self.get_cache_stats(),
        )

    def clear_cache(self) -> CacheActionResponse:
        removed = self.cache.clear()
        return CacheActionResponse(
            removed_entries=removed,
            config=self.get_cache_config(),
            stats=self.get_cache_stats(),
        )

    def invalidate_cache(self, payload: CacheInvalidateRequest) -> CacheActionResponse:
        removed = 0
        if payload.table_name:
            removed += self.cache.invalidate_table(payload.table_name)
        if payload.key:
            removed += 1 if self.cache.invalidate_key(payload.key) else 0
        return CacheActionResponse(
            removed_entries=removed,
            config=self.get_cache_config(),
            stats=self.get_cache_stats(),
        )

    # ---------------- Workload & Optimizer ----------------
    def get_workload_summary(self) -> WorkloadSummaryResponse:
        summary = self.monitor.get_summary()
        return WorkloadSummaryResponse(
            total_queries=summary["total_queries"],
            cache_hits=summary["cache_hits"],
            cache_misses=summary["cache_misses"],
            failed_queries=summary["failed_queries"],
            categories=summary["categories"],
            access_modes=summary["access_modes"],
            query_types=summary["query_types"],
            shards=summary["shards"],
            top_branches=[list(item) for item in summary["top_branches"]],
            top_products=[list(item) for item in summary["top_products"]],
            telemetry_failures=summary["telemetry_failures"],
        )

    def get_workload_hotspots(self) -> list[HotspotFindingSchema]:
        return [HotspotFindingSchema(**asdict(f)) for f in self.detector.detect(self.monitor)]

    def get_workload_recommendations(self) -> list[RecommendationSchema]:
        recs = self.advisor.recommend(self.monitor, cache=self.cache)
        return [RecommendationSchema(**asdict(r)) for r in recs]

    # ---------------- Benchmarks ----------------
    def list_benchmarks(self) -> list[BenchmarkReportSummary]:
        if not self.benchmark_dir.exists():
            return []
        files = sorted(self.benchmark_dir.glob("benchmark_*.json"), reverse=True)
        summaries: list[BenchmarkReportSummary] = []
        for path in files:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                checks = data.get("equivalence_checks", [])
                all_eq = all(
                    c.get("sharded_matches_baseline") and c.get("optimized_matches_baseline")
                    for c in checks
                )
                summaries.append(
                    BenchmarkReportSummary(
                        report_id=path.stem,
                        generated_at=str(data.get("generated_at", "")),
                        sharding_strategy=str(data.get("environment", {}).get("sharding_strategy", "unknown")),
                        cache_policy=str(data.get("configuration", {}).get("cache_policy", "unknown")),
                        iterations=int(data.get("configuration", {}).get("iterations", 0)),
                        warmup_runs=int(data.get("configuration", {}).get("warmup_runs", 0)),
                        all_equivalent=all_eq,
                    )
                )
            except Exception:  # noqa: BLE001
                continue
        return summaries

    def get_benchmark(self, report_id: str) -> dict[str, Any]:
        if not _SAFE_REPORT_ID.match(report_id):
            raise ValueError("Invalid benchmark report ID.")
        target = (self.benchmark_dir / f"{report_id}.json").resolve()
        if target.parent != self.benchmark_dir.resolve() or not target.exists():
            raise FileNotFoundError(f"Benchmark report '{report_id}' not found.")
        return json.loads(target.read_text(encoding="utf-8"))

    def run_benchmarks(self, payload: BenchmarkRunRequest) -> dict[str, Any]:
        pg_ok, pg_msg = check_connection()
        if not pg_ok:
            raise RuntimeError("PostgreSQL is unavailable for benchmarking.")

        with get_connection() as conn:
            strategy_name, _ = load_active_placement_map(conn, self.shard_cfg)

        cfg = BenchmarkConfig(
            warmup_runs=payload.warmup_runs,
            iterations=payload.iterations,
            cache_policy=payload.cache_policy,
            output_dir=self.benchmark_dir,
        )
        workloads = default_workloads()
        runner = BenchmarkRunner(cfg=cfg, shard_cfg=self.shard_cfg)
        results, checks = runner.run(workloads=workloads)
        report = build_report_dict(
            cfg,
            workloads,
            results,
            checks,
            postgres_version=pg_msg.split(",")[0],
            sharding_strategy=strategy_name,
        )
        saved_path = save_json_report(report, self.benchmark_dir)
        report["report_id"] = saved_path.stem
        return report
