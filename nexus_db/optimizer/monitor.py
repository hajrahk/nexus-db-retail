"""In-memory workload monitor with optional telemetry sink."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Protocol

from nexus_db.optimizer.classifier import classify_query
from nexus_db.optimizer.models import WorkloadEvent
from nexus_db.sharding.query_models import QueryRequest


class TelemetrySink(Protocol):
    def record_event(self, event: WorkloadEvent) -> bool: ...


class WorkloadMonitor:
    """Observes query activity, latency, shard load, and hot entities."""

    def __init__(self, telemetry: TelemetrySink | None = None) -> None:
        self._telemetry = telemetry
        self.events: list[WorkloadEvent] = []
        self.telemetry_failures: int = 0

        self.by_query_type: dict[str, dict[str, float | int]] = defaultdict(
            lambda: {"count": 0, "db_count": 0, "cache_hits": 0, "total_ms": 0.0, "db_total_ms": 0.0, "max_ms": 0.0}
        )
        self.by_category: Counter[str] = Counter()
        self.by_access_mode: Counter[str] = Counter()
        self.shard_counts: Counter[str] = Counter()
        self.shard_total_ms: defaultdict[str, float] = defaultdict(float)
        self.branch_counts: Counter[int] = Counter()
        self.product_counts: Counter[int] = Counter()
        self.repeated_miss_signatures: Counter[tuple[Any, ...]] = Counter()

    def record(
        self,
        req: QueryRequest,
        *,
        duration_ms: float,
        cache_hit: bool,
        shards_contacted: int,
        selected_shards: tuple[str, ...],
        per_shard_durations_ms: dict[str, float] | None = None,
        success: bool = True,
        error_type: str | None = None,
    ) -> WorkloadEvent:
        """Record one query observation without ever raising into caller."""
        category, access_mode = classify_query(req)
        effective_shards = () if cache_hit else selected_shards
        effective_contacted = 0 if cache_hit else shards_contacted

        event = WorkloadEvent(
            query_type=req.query_type,
            category=category,
            access_mode=access_mode,
            duration_ms=round(duration_ms, 3),
            cache_hit=cache_hit,
            shards_contacted=effective_contacted,
            selected_shards=effective_shards,
            branch_id=req.branch_id,
            product_id=req.product_id,
            success=success,
            error_type=error_type,
        )
        self.events.append(event)

        qt = self.by_query_type[req.query_type]
        qt["count"] += 1
        qt["total_ms"] += duration_ms
        if duration_ms > qt["max_ms"]:
            qt["max_ms"] = duration_ms
        if cache_hit:
            qt["cache_hits"] += 1
        elif success:
            qt["db_count"] += 1
            qt["db_total_ms"] += duration_ms

        self.by_category[category] += 1
        self.by_access_mode[access_mode] += 1

        if not cache_hit and success:
            for shard in effective_shards:
                self.shard_counts[shard] += 1
                if per_shard_durations_ms and shard in per_shard_durations_ms:
                    self.shard_total_ms[shard] += per_shard_durations_ms[shard]
            sig = (req.query_type, req.branch_id, req.product_id, req.status, req.category, req.limit, req.offset)
            self.repeated_miss_signatures[sig] += 1

        if req.branch_id is not None:
            self.branch_counts[req.branch_id] += 1
        if req.product_id is not None:
            self.product_counts[req.product_id] += 1

        if self._telemetry is not None:
            try:
                ok = self._telemetry.record_event(event)
                if not ok:
                    self.telemetry_failures += 1
            except Exception:  # noqa: BLE001 - monitoring must never break queries
                self.telemetry_failures += 1

        return event

    def record_write(
        self,
        operation: str,
        *,
        duration_ms: float,
        selected_shards: tuple[str, ...],
        branch_id: int | None = None,
        product_id: int | None = None,
        success: bool = True,
        error_type: str | None = None,
    ) -> WorkloadEvent:
        """Record a transactional write operation without ever raising into caller."""
        event = WorkloadEvent(
            query_type=operation,
            category="point_lookup",
            access_mode="write",
            duration_ms=round(duration_ms, 3),
            cache_hit=False,
            shards_contacted=len(selected_shards) if success else 0,
            selected_shards=selected_shards if success else (),
            branch_id=branch_id,
            product_id=product_id,
            success=success,
            error_type=error_type,
        )
        self.events.append(event)

        qt = self.by_query_type[operation]
        qt["count"] += 1
        qt["total_ms"] += duration_ms
        if duration_ms > qt["max_ms"]:
            qt["max_ms"] = duration_ms
        if success:
            qt["db_count"] += 1
            qt["db_total_ms"] += duration_ms

        self.by_category["point_lookup"] += 1
        self.by_access_mode["write"] += 1

        if success:
            for shard in selected_shards:
                self.shard_counts[shard] += 1
                self.shard_total_ms[shard] += duration_ms
        if branch_id is not None:
            self.branch_counts[branch_id] += 1
        if product_id is not None:
            self.product_counts[product_id] += 1

        if self._telemetry is not None:
            try:
                if not self._telemetry.record_event(event):
                    self.telemetry_failures += 1
            except Exception:  # noqa: BLE001
                self.telemetry_failures += 1
        return event

    def get_summary(self) -> dict[str, Any]:
        total = len(self.events)
        hits = sum(1 for e in self.events if e.cache_hit)
        failures = sum(1 for e in self.events if not e.success)

        query_stats: dict[str, dict[str, Any]] = {}
        for qtype, data in self.by_query_type.items():
            cnt = int(data["count"])
            db_cnt = int(data["db_count"])
            query_stats[qtype] = {
                "count": cnt,
                "db_count": db_cnt,
                "cache_hits": int(data["cache_hits"]),
                "avg_ms": round(float(data["total_ms"]) / cnt, 2) if cnt else 0.0,
                "avg_db_ms": round(float(data["db_total_ms"]) / db_cnt, 2) if db_cnt else 0.0,
                "max_ms": round(float(data["max_ms"]), 2),
            }

        shard_stats = {
            shard: {
                "queries": count,
                "total_ms": round(self.shard_total_ms[shard], 2),
            }
            for shard, count in sorted(self.shard_counts.items())
        }

        return {
            "total_queries": total,
            "cache_hits": hits,
            "cache_misses": total - hits - failures,
            "failed_queries": failures,
            "categories": dict(self.by_category),
            "access_modes": dict(self.by_access_mode),
            "query_types": query_stats,
            "shards": shard_stats,
            "top_branches": self.branch_counts.most_common(5),
            "top_products": self.product_counts.most_common(5),
            "telemetry_failures": self.telemetry_failures,
        }
