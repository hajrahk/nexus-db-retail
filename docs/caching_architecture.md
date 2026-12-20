# NEXUS DB — Caching Architecture

## Overview

`nexus_db/caching/` provides an in-memory query result cache integrated into `QueryRouter`. On a cache hit, `QueryRouter.execute()` returns the cached `QueryResult` immediately without opening a database connection or running SQL.

```
QueryRequest ──► build_cache_key(req)
                       │
                ┌──────┴───────┐
             Cache Hit     Cache Miss (or use_cache=False)
                │              │
                ▼              ▼
        Return cached     QueryRouter executes on shard(s)
        (0 shards hit)         │
                               ▼
                         CacheManager.put(key, result, tables)
```

## Policies

1. **LRU (`LRUCache`)**: Uses an `OrderedDict` to track recency; evicts the least recently accessed entry when `max_size` is reached.
2. **LFU (`LFUCache`)**: Tracks access frequency per entry with frequency buckets and LRU tie-breaking; evicts the least frequently used entry.
3. **TTL (`TTLCache`)**: Expires entries automatically after `default_ttl_seconds`, purging stale entries on access/insert and falling back to LRU when full.
4. **Adaptive (`AdaptiveCache`)**: Monitors a sliding window (`adaptive_window`) of hits/misses. If the window hit ratio drops below `adaptive_switch_threshold`, it swaps between LRU and LFU while preserving all live non-expired entries.

## Cache Key Design & Safety
`build_cache_key(req)` serializes all `QueryRequest` fields (`query_type`, `branch_id`, `product_id`, `category`, `status`, `low_stock_only`, `date_from`, `date_to`, `sort_by`, `sort_desc`, `limit`, `offset`) into canonical JSON and hashes it with SHA-256. Different branch IDs, filters, or pagination windows never collide. Failed queries (`UnknownBranchError`, `ShardExecutionError`) are never cached.

## Invalidation
- `invalidate_key(key)`: Removes a single entry.
- `invalidate_table(table_name)`: Removes all cached entries tagged with `table_name` via `QUERY_TABLE_DEPENDENCIES` (e.g., invalidating `"orders"` clears `orders_search`, `branch_sales_summary`, and `product_sales_summary`).
- `clear()`: Empties the entire cache.
- `use_cache=False` on `QueryRouter.execute(...)`: Bypasses the cache for a single query.

## Statistics (`CacheStats`)
Tracks `hits`, `misses`, `hit_ratio`, `evictions`, `expirations`, `bypasses`, `invalidations`, `current_size`, `db_queries_avoided`, `avg_cache_time_ms`, and `avg_db_time_ms`.

## Limitations
- Cache is process-local in-memory (not shared across separate Python processes).
- Writes performed directly in SQL outside `QueryRouter` / `CacheManager` will not trigger `invalidate_table()` automatically until a write-through layer is added.
