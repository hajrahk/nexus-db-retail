# NEXUS DB — Query Routing & Scatter-Gather

## Routing Architecture

`QueryRouter` sits between the application and the four logical PostgreSQL shards (`shard_1`..`shard_4`), reading the active strategy and branch placement from `nexus_meta`:

```
QueryRequest (validated, no raw SQL)
       │
       ▼
  QueryRouter ──► nexus_meta (active strategy + branch_placement)
       │
       ├── branch_id present ──────────► Single-shard execution (1 shard)
       ├── reference_products ─────────► Single-shard execution (shard_1)
       └── no branch_id ───────────────► Scatter-gather (all 4 shards)
                                                │
                                                ▼
                                         Merge + Re-aggregate
                                         Global Sort + Slice [offset : offset+limit]
                                                │
                                                ▼
                                         QueryResult + RoutingExplanation
```

## Supported Query Types (`QueryRequest`)
- `inventory_lookup`: Stock levels joined with branch and product info.
- `orders_search`: Customer orders filtered by branch, status, and date range.
- `branch_sales_summary`: Order count and revenue grouped by `branch_id`.
- `product_sales_summary`: Units sold and revenue grouped by `product_id`.
- `reference_products`: Replicated product catalog lookup (contacts 1 shard).

All user inputs are validated against allowlists (`sort_by`, `status`, `limit`, `offset`) and passed exclusively as `%s` SQL parameters.

## Single-Shard vs. Scatter-Gather

- **Single-Shard Routing:** When `branch_id` is provided, the router verifies it exists in `nexus_meta.branch_placement` (raising `UnknownBranchError` otherwise) and executes parameterized SQL only on that branch's shard.
- **Scatter-Gather & Result Merging:** When `branch_id` is omitted, the router queries all 4 shards:
  - **Global Pagination:** For non-aggregated queries (`orders_search`, `inventory_lookup`), each shard runs `LIMIT (offset + limit) OFFSET 0`. The coordinator merges all rows, sorts globally, and slices `[offset : offset + limit]` so cross-shard pagination is exact.
  - **Cross-Shard Re-Aggregation:** For `product_sales_summary`, each shard returns partial `SUM(quantity)` and `SUM(quantity * unit_price)` per `product_id`, and the coordinator sums those partials before global sorting and pagination.
  - **Explicit Failure Handling:** If any shard fails, `ShardExecutionError` is raised with the failing shard names rather than silently returning incomplete data.

## Routing Explanation

Every `QueryResult.explanation` (`RoutingExplanation`) records:
- `query_type` and `intent`
- `execution_mode` (`"single_shard"` or `"scatter_gather"`)
- `routing_strategy` (`"range"` or `"hash"`)
- `selected_shards` and `shards_contacted`
- `reason` (human-readable explanation)
- `duration_ms` and `per_shard_durations_ms`

## Examples

```python
from nexus_db.sharding import QueryRequest, QueryRouter

router = QueryRouter()

# Single-shard lookup
inv = router.execute(QueryRequest(query_type="inventory_lookup", branch_id=14, low_stock_only=True, limit=5))

# Scatter-gather with global pagination
orders = router.execute(QueryRequest(query_type="orders_search", status="delivered", sort_by="total_amount", limit=5, offset=5))
```

## Demo & Limitations
Run the live demo against PostgreSQL:
```powershell
.\.venv\Scripts\python.exe -m scripts.demo_routing
```
**Limitations:** All four shards are schemas inside one PostgreSQL server, so execution is sequential over a single connection and shares server CPU/disk/memory rather than representing independent network nodes.
