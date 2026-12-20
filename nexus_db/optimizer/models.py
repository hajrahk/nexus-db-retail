"""Data models for workload events, hotspots, and optimization recommendations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

WorkloadCategory = Literal["point_lookup", "range_search", "aggregation", "reference_data"]
AccessMode = Literal["read", "write"]


@dataclass(frozen=True)
class WorkloadEvent:
    """One observed query execution or cache hit (contains no credentials)."""

    query_type: str
    category: WorkloadCategory
    access_mode: AccessMode
    duration_ms: float
    cache_hit: bool
    shards_contacted: int
    selected_shards: tuple[str, ...]
    branch_id: int | None = None
    product_id: int | None = None
    success: bool = True
    error_type: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["selected_shards"] = list(self.selected_shards)
        return data


@dataclass(frozen=True)
class HotspotFinding:
    """A detected workload hotspot backed by quantitative thresholds."""

    kind: Literal["product", "branch", "shard", "slow_query_type"]
    target: str
    metric_value: float
    threshold: float
    observations: int
    reason: str


@dataclass(frozen=True)
class OptimizationRecommendation:
    """Explainable optimization advice with supporting evidence."""

    code: str
    priority: Literal["high", "medium", "low"]
    title: str
    action: str
    evidence: dict[str, Any]
