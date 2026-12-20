"""Representative benchmark workloads and unsharded baseline SQL execution."""

from __future__ import annotations

from typing import Any

import psycopg
from psycopg.rows import dict_row

from nexus_db.benchmarking.models import WorkloadSpec
from nexus_db.sharding.query_models import QueryRequest
from nexus_db.sharding.router import _build_shard_sql


def default_workloads() -> list[WorkloadSpec]:
    """Return the 5 representative retail query workloads."""
    return [
        WorkloadSpec(
            name="inventory_point_lookup",
            description="Single-branch, single-product inventory lookup (branch_id=9, product_id=677)",
            request=QueryRequest(
                query_type="inventory_lookup",
                branch_id=9,
                product_id=677,
                limit=5,
            ),
        ),
        WorkloadSpec(
            name="orders_search_branch",
            description="Recent delivered orders for a single branch (branch_id=14)",
            request=QueryRequest(
                query_type="orders_search",
                branch_id=14,
                status="delivered",
                sort_by="order_date",
                sort_desc=True,
                limit=10,
            ),
        ),
        WorkloadSpec(
            name="branch_sales_summary",
            description="Order count and revenue per branch across all branches",
            request=QueryRequest(
                query_type="branch_sales_summary",
                sort_by="total_revenue",
                sort_desc=True,
                limit=10,
            ),
        ),
        WorkloadSpec(
            name="product_sales_summary",
            description="Top-selling products by revenue across all branches",
            request=QueryRequest(
                query_type="product_sales_summary",
                sort_by="total_revenue",
                sort_desc=True,
                limit=10,
            ),
        ),
        WorkloadSpec(
            name="reference_products",
            description="Product catalog lookup filtered by category='Electronics'",
            request=QueryRequest(
                query_type="reference_products",
                category="Electronics",
                sort_by="unit_price",
                sort_desc=True,
                limit=10,
            ),
        ),
    ]


def execute_baseline_query(
    conn: psycopg.Connection,
    req: QueryRequest,
    source_schema: str = "public",
) -> list[dict[str, Any]]:
    """Execute the equivalent SQL directly on the unsharded `public` tables."""
    query, params = _build_shard_sql(source_schema, req, is_scatter=False)
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, params).fetchall()
