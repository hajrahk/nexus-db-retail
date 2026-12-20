"""Structured, SQL-injection-safe query request and routing explanation models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

QueryType = Literal[
    "inventory_lookup",
    "orders_search",
    "branch_sales_summary",
    "product_sales_summary",
    "reference_products",
]

ALLOWED_SORT_FIELDS: dict[str, tuple[str, ...]] = {
    "inventory_lookup": ("quantity", "updated_at", "product_id", "branch_id", "unit_price", "name"),
    "orders_search": ("order_date", "total_amount", "order_id"),
    "branch_sales_summary": ("total_revenue", "order_count", "branch_id"),
    "product_sales_summary": ("total_revenue", "units_sold", "product_id"),
    "reference_products": ("product_id", "unit_price", "name"),
}

DEFAULT_SORT_FIELDS: dict[str, str] = {
    "inventory_lookup": "quantity",
    "orders_search": "order_date",
    "branch_sales_summary": "total_revenue",
    "product_sales_summary": "total_revenue",
    "reference_products": "product_id",
}

VALID_ORDER_STATUSES = ("pending", "paid", "shipped", "delivered", "cancelled")


class UnknownBranchError(ValueError):
    """Raised when a query specifies a branch_id that is invalid or unplaced."""


class ShardExecutionError(RuntimeError):
    """Raised when one or more shards fail during routed or scatter-gather execution."""

    def __init__(self, message: str, failed_shards: dict[str, str]) -> None:
        super().__init__(message)
        self.failed_shards = failed_shards


@dataclass(frozen=True)
class QueryRequest:
    """Validated query specification routed by `QueryRouter` (no raw SQL)."""

    query_type: QueryType
    branch_id: int | None = None
    product_id: int | None = None
    category: str | None = None
    search: str | None = None
    status: str | None = None
    low_stock_only: bool = False
    date_from: datetime | None = None
    date_to: datetime | None = None
    sort_by: str | None = None
    sort_desc: bool = True
    limit: int = 20
    offset: int = 0

    def __post_init__(self) -> None:
        if self.query_type not in ALLOWED_SORT_FIELDS:
            raise ValueError(f"Unsupported query_type '{self.query_type}'.")
        if self.branch_id is not None and self.branch_id < 1:
            raise UnknownBranchError(f"branch_id must be >= 1, got {self.branch_id}.")
        if self.product_id is not None and self.product_id < 1:
            raise ValueError(f"product_id must be >= 1, got {self.product_id}.")
        if self.status is not None and self.status not in VALID_ORDER_STATUSES:
            raise ValueError(f"Invalid status '{self.status}'. Must be one of {VALID_ORDER_STATUSES}.")
        if self.limit < 1 or self.limit > 1000:
            raise ValueError("limit must be between 1 and 1000.")
        if self.offset < 0:
            raise ValueError("offset must be >= 0.")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from cannot be after date_to.")

        resolved_sort = self.sort_by or DEFAULT_SORT_FIELDS[self.query_type]
        if resolved_sort not in ALLOWED_SORT_FIELDS[self.query_type]:
            raise ValueError(
                f"Invalid sort_by '{resolved_sort}' for {self.query_type}. "
                f"Allowed: {ALLOWED_SORT_FIELDS[self.query_type]}"
            )

    @property
    def effective_sort_by(self) -> str:
        return self.sort_by or DEFAULT_SORT_FIELDS[self.query_type]


@dataclass(frozen=True)
class RoutingExplanation:
    """Human-readable audit trail of how a query was routed and executed."""

    query_type: str
    intent: str
    execution_mode: Literal["single_shard", "scatter_gather"]
    routing_strategy: str
    selected_shards: tuple[str, ...]
    shards_contacted: int
    reason: str
    duration_ms: float
    per_shard_durations_ms: dict[str, float]
    cache_hit: bool = False


@dataclass(frozen=True)
class QueryResult:
    """Merged query rows plus routing explanation."""

    rows: list[dict[str, Any]]
    total_merged_rows: int
    explanation: RoutingExplanation
