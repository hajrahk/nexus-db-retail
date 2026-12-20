"""Demonstrate single-shard routing and scatter-gather execution on live shards.

Usage:
    .venv\\Scripts\\python.exe -m scripts.demo_routing
"""

from __future__ import annotations

import sys

from nexus_db.database import check_connection
from nexus_db.sharding import QueryRequest, QueryRouter


def _show(title: str, router: QueryRouter, req: QueryRequest) -> None:
    res = router.execute(req)
    exp = res.explanation
    print(f"\n=== {title} ===")
    print(f"  Intent           : {exp.intent}")
    print(f"  Mode             : {exp.execution_mode}")
    print(f"  Strategy         : {exp.routing_strategy}")
    print(f"  Selected shards  : {exp.selected_shards} ({exp.shards_contacted} contacted)")
    print(f"  Reason           : {exp.reason}")
    print(f"  Duration (ms)    : {exp.duration_ms} (per shard: {exp.per_shard_durations_ms})")
    print(f"  Rows returned    : {len(res.rows)} (merged pool: {res.total_merged_rows})")
    for row in res.rows[:3]:
        print(f"    {row}")


def main() -> int:
    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1
    print(f"Connected: {msg.split(',')[0]}")

    router = QueryRouter()
    _show(
        "1. Single-Shard Inventory Lookup (branch_id=14, low stock)",
        router,
        QueryRequest(query_type="inventory_lookup", branch_id=14, low_stock_only=True, limit=5),
    )
    _show(
        "2. Scatter-Gather Top Orders (no branch_id, sorted by total_amount DESC, offset=5, limit=5)",
        router,
        QueryRequest(
            query_type="orders_search",
            status="delivered",
            sort_by="total_amount",
            sort_desc=True,
            limit=5,
            offset=5,
        ),
    )
    _show(
        "3. Scatter-Gather Product Sales Aggregation (all shards merged)",
        router,
        QueryRequest(query_type="product_sales_summary", sort_by="total_revenue", sort_desc=True, limit=5),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
