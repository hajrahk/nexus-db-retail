"""Unit and integration tests for the intelligent caching engine."""

from __future__ import annotations

import psycopg
import pytest

from nexus_db import config
from nexus_db.caching import (
    AdaptiveCache,
    CacheConfig,
    CacheManager,
    LFUCache,
    LRUCache,
    TTLCache,
    build_cache_key,
)
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import (
    QueryRequest,
    QueryRouter,
    ShardConfig,
    ShardExecutionError,
    distribute_shards,
    get_strategy,
)
from nexus_db.sharding.router import _default_executor
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


class FakeClock:
    def __init__(self, start: float = 100.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


# ---------------- Policy unit tests ----------------
def test_lru_eviction_order():
    cache = LRUCache(max_size=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a")[1] is True  # 'a' is now most recently used; 'b' is LRU
    evictions, _ = cache.put("c", 3)
    assert evictions == 1
    assert cache.get("b")[1] is False
    assert cache.get("a")[0] == 1
    assert cache.get("c")[0] == 3


def test_lfu_eviction_order():
    cache = LFUCache(max_size=2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")  # freq(a)=2, freq(b)=1
    cache.get("a")  # freq(a)=3
    evictions, _ = cache.put("c", 3)  # 'b' has lowest freq -> evicted
    assert evictions == 1
    assert cache.get("b")[1] is False
    assert cache.get("a")[0] == 1
    assert cache.get("c")[0] == 3


def test_ttl_expiration():
    clock = FakeClock()
    cache = TTLCache(max_size=5, default_ttl_seconds=10.0, clock=clock)
    cache.put("k1", "val1")
    assert cache.get("k1")[:2] == ("val1", True)

    clock.advance(10.5)
    val, hit, expired = cache.get("k1")
    assert hit is False
    assert val is None
    assert expired == 1
    assert cache.size() == 0


def test_adaptive_policy_switches_when_hit_rate_is_low():
    clock = FakeClock()
    cache = AdaptiveCache(
        max_size=3,
        default_ttl_seconds=60.0,
        window_size=4,
        switch_threshold=0.5,
        clock=clock,
    )
    assert cache.active_subpolicy == "lru"
    cache.put("keep", "v", tables=("orders",))

    # 4 misses -> hit_rate = 0.0 < 0.5 -> switches to LFU
    for i in range(4):
        cache.get(f"miss_{i}")
    assert cache.active_subpolicy == "lfu"
    assert cache.switches == 1
    # Live entry preserved across switch
    assert cache.get("keep")[0] == "v"


def test_cache_keys_are_unique_across_parameters():
    k1 = build_cache_key(QueryRequest(query_type="orders_search", branch_id=1, limit=10, offset=0))
    k2 = build_cache_key(QueryRequest(query_type="orders_search", branch_id=2, limit=10, offset=0))
    k3 = build_cache_key(QueryRequest(query_type="orders_search", branch_id=1, limit=10, offset=10))
    k4 = build_cache_key(QueryRequest(query_type="orders_search", branch_id=1, sort_by="total_amount", limit=10))
    assert len({k1, k2, k3, k4}) == 4


def test_manual_table_and_clear_invalidation():
    mgr = CacheManager(CacheConfig(policy="lru", max_size=10))
    mgr.put("k_orders", "r1", tables=("orders",))
    mgr.put("k_inv", "r2", tables=("inventory", "products"))
    mgr.put("k_prod", "r3", tables=("products",))

    assert mgr.invalidate_key("k_prod") is True
    assert mgr.invalidate_key("k_prod") is False
    assert mgr.invalidate_table("orders") == 1
    assert mgr.get("k_orders")[1] is False
    assert mgr.get("k_inv")[1] is True

    assert mgr.clear() == 1
    assert mgr.get_stats().current_size == 0


# ---------------- QueryRouter integration tests (rolled back) ----------------
TEST_SHARDS = ("ca_shard_1", "ca_shard_2", "ca_shard_3", "ca_shard_4")
TEST_CFG = ShardConfig(shard_names=TEST_SHARDS, source_schema="ca_src", meta_schema="ca_meta")


@pytest.fixture
def cached_env():
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        gen_cfg = GenerationConfig(branches=6, products=10, orders=24, batch_size=24, seed=11, truncate=True)
        populate_database(gen_cfg, conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        strat = get_strategy("hash", shard_names=TEST_SHARDS)
        distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=conn)
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_router_cache_hit_avoids_db_and_bypass_works(cached_env):
    db_calls = 0

    def counting_executor(conn, shard_name, query, params):
        nonlocal db_calls
        db_calls += 1
        return _default_executor(conn, shard_name, query, params)

    cache = CacheManager(CacheConfig(policy="lru", max_size=50))
    router = QueryRouter(cfg=TEST_CFG, executor=counting_executor, cache=cache)
    req = QueryRequest(query_type="orders_search", branch_id=2, limit=5)

    # 1. Miss -> hits DB once
    res1 = router.execute(req, conn=cached_env)
    assert res1.explanation.cache_hit is False
    assert res1.explanation.shards_contacted == 1
    assert db_calls == 1

    # 2. Hit -> 0 DB calls
    res2 = router.execute(req, conn=cached_env)
    assert res2.explanation.cache_hit is True
    assert res2.explanation.shards_contacted == 0
    assert res2.rows == res1.rows
    assert db_calls == 1

    # 3. Bypass -> hits DB again
    res3 = router.execute(req, conn=cached_env, use_cache=False)
    assert res3.explanation.cache_hit is False
    assert db_calls == 2

    # 4. Table invalidation -> next call hits DB
    assert cache.invalidate_table("orders") == 1
    res4 = router.execute(req, conn=cached_env)
    assert res4.explanation.cache_hit is False
    assert db_calls == 3

    stats = cache.get_stats()
    assert stats.hits == 1
    assert stats.misses == 2
    assert stats.bypasses == 1
    assert stats.db_queries_avoided == 1


@requires_db
def test_failed_queries_are_never_cached(cached_env):
    def failing_executor(conn, shard_name, query, params):
        raise RuntimeError("simulated outage")

    cache = CacheManager(CacheConfig(policy="lru", max_size=20))
    router = QueryRouter(cfg=TEST_CFG, executor=failing_executor, cache=cache)

    with pytest.raises(ShardExecutionError):
        router.execute(QueryRequest(query_type="orders_search", limit=5), conn=cached_env)

    assert cache.get_stats().current_size == 0
