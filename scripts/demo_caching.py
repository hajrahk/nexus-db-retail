"""Demonstrate cache miss, cache hit, invalidation, and stats with QueryRouter.

Usage:
    .venv\\Scripts\\python.exe -m scripts.demo_caching
"""

from __future__ import annotations

import sys

from nexus_db.caching import CacheConfig, CacheManager
from nexus_db.database import check_connection
from nexus_db.sharding import QueryRequest, QueryRouter


def main() -> int:
    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1
    print(f"Connected: {msg.split(',')[0]}")

    cache = CacheManager(CacheConfig(policy="adaptive", max_size=100, default_ttl_seconds=60.0))
    router = QueryRouter(cache=cache)

    req = QueryRequest(
        query_type="product_sales_summary",
        sort_by="total_revenue",
        sort_desc=True,
        limit=5,
    )

    # 1. Empty cache -> DB scatter-gather
    r1 = router.execute(req)
    print(
        f"\n1. First run (empty cache): cache_hit={r1.explanation.cache_hit}, "
        f"shards={r1.explanation.shards_contacted}, duration={r1.explanation.duration_ms} ms"
    )

    # 2. Repeat query -> Cache hit
    r2 = router.execute(req)
    print(
        f"2. Second run (cached):     cache_hit={r2.explanation.cache_hit}, "
        f"shards={r2.explanation.shards_contacted}, duration={r2.explanation.duration_ms} ms"
    )

    # 3. Table invalidation -> forces fresh DB query
    removed = cache.invalidate_table("order_items")
    print(f"\n3. Invalidated table 'order_items' ({removed} entry removed).")

    r3 = router.execute(req)
    print(
        f"4. After invalidation:      cache_hit={r3.explanation.cache_hit}, "
        f"shards={r3.explanation.shards_contacted}, duration={r3.explanation.duration_ms} ms"
    )

    print("\nCache statistics:")
    for k, v in cache.get_stats().to_dict().items():
        print(f"  {k:<22}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
