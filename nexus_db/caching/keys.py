"""Canonical cache key generation and query-to-table dependency mapping."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from nexus_db.sharding.query_models import QueryRequest

QUERY_TABLE_DEPENDENCIES: dict[str, tuple[str, ...]] = {
    "inventory_lookup": ("inventory", "branches", "products"),
    "orders_search": ("orders",),
    "branch_sales_summary": ("orders", "branches"),
    "product_sales_summary": ("order_items", "orders", "products"),
    "reference_products": ("products",),
}


def build_cache_key(req: "QueryRequest", strategy_name: str = "") -> str:
    """Build a deterministic, collision-free canonical key for `QueryRequest`."""
    payload = {
        "strategy": strategy_name,
        "query_type": req.query_type,
        "branch_id": req.branch_id,
        "product_id": req.product_id,
        "category": req.category,
        "search": req.search,
        "status": req.status,
        "low_stock_only": req.low_stock_only,
        "date_from": req.date_from.isoformat() if req.date_from else None,
        "date_to": req.date_to.isoformat() if req.date_to else None,
        "sort_by": req.effective_sort_by,
        "sort_desc": req.sort_desc,
        "limit": req.limit,
        "offset": req.offset,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    digest = hashlib.sha256(encoded).hexdigest()
    return f"{req.query_type}:{digest}"
