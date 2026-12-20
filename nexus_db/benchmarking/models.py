"""Data models for NEXUS DB benchmarking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from nexus_db.caching.config import CachePolicyName
from nexus_db.sharding.query_models import QueryRequest

BenchmarkMode = Literal["baseline", "sharded", "optimized_cold", "optimized_warm"]


@dataclass(frozen=True)
class BenchmarkConfig:
    """Configurable benchmark parameters."""

    warmup_runs: int = 2
    iterations: int = 10
    cache_policy: CachePolicyName = "adaptive"
    cache_max_size: int = 200
    cache_ttl_seconds: float = 60.0
    source_schema: str = "public"
    output_dir: Path = Path("data/benchmarks")

    def __post_init__(self) -> None:
        if self.warmup_runs < 0:
            raise ValueError("warmup_runs must be >= 0.")
        if self.iterations < 1:
            raise ValueError("iterations must be >= 1.")
        if self.cache_max_size < 1:
            raise ValueError("cache_max_size must be >= 1.")


@dataclass(frozen=True)
class WorkloadSpec:
    """One named benchmark workload wrapping a QueryRequest."""

    name: str
    description: str
    request: QueryRequest


@dataclass(frozen=True)
class LatencyStats:
    """Summary latency and throughput metrics."""

    samples: int
    mean_ms: float
    median_ms: float
    min_ms: float
    max_ms: float
    p95_ms: float
    p99_ms: float
    total_ms: float
    throughput_qps: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModeResult:
    """Measured outcome for one (workload, mode) pair."""

    mode: BenchmarkMode
    workload_name: str
    warmup_runs: int
    iterations: int
    success_count: int
    failure_count: int
    errors: list[str] = field(default_factory=list)
    latency: LatencyStats | None = None
    shard_queries_executed: int = 0
    db_queries_executed: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    cache_hit_ratio: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["latency"] = self.latency.to_dict() if self.latency else None
        return data


@dataclass(frozen=True)
class EquivalenceCheck:
    """Verifies that sharded and cached modes return the same rows as baseline."""

    workload_name: str
    baseline_row_count: int
    sharded_matches_baseline: bool
    optimized_matches_baseline: bool
    details: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
