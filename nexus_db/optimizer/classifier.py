"""Classify structured QueryRequest objects into workload categories."""

from __future__ import annotations

from nexus_db.optimizer.models import AccessMode, WorkloadCategory
from nexus_db.sharding.query_models import QueryRequest


def classify_query(req: QueryRequest) -> tuple[WorkloadCategory, AccessMode]:
    """Return (workload_category, access_mode) for a QueryRequest."""
    if req.query_type == "reference_products":
        return "reference_data", "read"
    if req.query_type in ("branch_sales_summary", "product_sales_summary"):
        return "aggregation", "read"
    if req.query_type == "inventory_lookup":
        if req.branch_id is not None and req.product_id is not None:
            return "point_lookup", "read"
        return "range_search", "read"
    return "range_search", "read"
