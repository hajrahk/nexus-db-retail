"""Pydantic request and response schemas for the NEXUS DB API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from nexus_db.sharding.query_models import QueryType


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    postgres_ok: bool
    postgres_summary: str
    postgres_message: str
    mongo_ok: bool
    mongo_db: str
    mongo_error: str | None = None
    active_strategy: str | None = None


class ShardingStatsResponse(BaseModel):
    active_strategy: str | None
    source: dict[str, int]
    shards: dict[str, dict[str, int]]


class BranchPlacementItem(BaseModel):
    branch_id: int
    shard_name: str
    strategy: str


class ShardingPlacementResponse(BaseModel):
    active_strategy: str | None
    total_branches: int
    by_shard: dict[str, list[int]]
    placements: list[BranchPlacementItem]


class QueryExecuteRequest(BaseModel):
    query_type: QueryType
    branch_id: int | None = Field(default=None, ge=1)
    product_id: int | None = Field(default=None, ge=1)
    category: str | None = Field(default=None, max_length=60)
    status: Literal["pending", "paid", "shipped", "delivered", "cancelled"] | None = None
    low_stock_only: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None
    sort_by: str | None = Field(default=None, max_length=40)
    sort_desc: bool = True
    limit: int = Field(default=20, ge=1, le=1000)
    offset: int = Field(default=0, ge=0)


class RoutingExplanationSchema(BaseModel):
    query_type: str
    intent: str
    execution_mode: Literal["single_shard", "scatter_gather"]
    routing_strategy: str
    selected_shards: list[str]
    shards_contacted: int
    reason: str
    duration_ms: float
    per_shard_durations_ms: dict[str, float]


class QueryExecuteResponse(BaseModel):
    rows: list[dict[str, Any]]
    total_merged_rows: int
    explanation: RoutingExplanationSchema


class HotspotFindingSchema(BaseModel):
    kind: str
    target: str
    metric_value: float
    threshold: float
    observations: int
    reason: str


class RecommendationSchema(BaseModel):
    code: str
    priority: Literal["high", "medium", "low"]
    title: str
    action: str
    evidence: dict[str, Any]


class WorkloadSummaryResponse(BaseModel):
    total_queries: int
    cache_hits: int
    cache_misses: int
    failed_queries: int
    categories: dict[str, int]
    access_modes: dict[str, int]
    query_types: dict[str, dict[str, Any]]
    shards: dict[str, dict[str, Any]]
    top_branches: list[list[Any]]
    top_products: list[list[Any]]
    telemetry_failures: int


class BenchmarkRunRequest(BaseModel):
    warmup_runs: int = Field(default=1, ge=0, le=10)
    iterations: int = Field(default=3, ge=1, le=25)


class BenchmarkReportSummary(BaseModel):
    report_id: str
    generated_at: str
    sharding_strategy: str
    iterations: int
    warmup_runs: int
    all_equivalent: bool


class OverviewResponse(BaseModel):
    health: HealthResponse
    sharding: ShardingStatsResponse | None
    workload: WorkloadSummaryResponse
    hotspots: list[HotspotFindingSchema]
    latest_benchmark: dict[str, Any] | None
