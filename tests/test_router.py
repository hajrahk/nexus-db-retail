"""Unit and isolated integration tests for the intelligent query router."""

from __future__ import annotations

import psycopg
import pytest

from nexus_db import config
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import (
    QueryRequest,
    QueryRouter,
    ShardConfig,
    ShardExecutionError,
    UnknownBranchError,
    distribute_shards,
    get_strategy,
)
from nexus_db.sharding.router import _default_executor
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

TEST_SHARDS = ("rt_shard_1", "rt_shard_2", "rt_shard_3", "rt_shard_4")
TEST_CFG = ShardConfig(
    shard_names=TEST_SHARDS,
    source_schema="rt_src",
    meta_schema="rt_meta",
)


# ---------------- Unit tests (no database needed) ----------------
def test_query_request_rejects_unsafe_or_invalid_inputs():
    with pytest.raises(UnknownBranchError):
        QueryRequest(query_type="orders_search", branch_id=0)
    with pytest.raises(ValueError, match="sort_by"):
        QueryRequest(query_type="orders_search", sort_by="drop_table")
    with pytest.raises(ValueError, match="status"):
        QueryRequest(query_type="orders_search", status="hacked")
    with pytest.raises(ValueError, match="offset"):
        QueryRequest(query_type="orders_search", offset=-1)


# ---------------- Isolated integration tests (rolled back) ----------------
@pytest.fixture
def routed_env():
    """Set up an isolated 4-shard environment inside a rolled-back transaction."""
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        gen_cfg = GenerationConfig(branches=8, products=12, orders=40, batch_size=40, seed=77, truncate=True)
        populate_database(gen_cfg, conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        yield conn
    finally:
        conn.rollback()
        conn.close()


@pytest.mark.parametrize("strategy_name", ["range", "hash"])
@requires_db
def test_single_shard_routing_range_and_hash(routed_env, strategy_name):
    strat = get_strategy(strategy_name, shard_names=TEST_SHARDS, min_id=1, max_id=8)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)

    router = QueryRouter(cfg=TEST_CFG)
    res = router.execute(QueryRequest(query_type="orders_search", branch_id=3, limit=10), conn=routed_env)

    exp = res.explanation
    assert exp.execution_mode == "single_shard"
    assert exp.routing_strategy == strategy_name
    assert exp.shards_contacted == 1
    assert exp.selected_shards == (strat.get_shard(3),)
    assert all(r["branch_id"] == 3 for r in res.rows)


@requires_db
def test_reference_products_routes_to_single_shard(routed_env):
    strat = get_strategy("hash", shard_names=TEST_SHARDS)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)

    router = QueryRouter(cfg=TEST_CFG)
    res = router.execute(QueryRequest(query_type="reference_products", limit=5), conn=routed_env)
    assert res.explanation.execution_mode == "single_shard"
    assert res.explanation.shards_contacted == 1
    assert len(res.rows) == 5


@requires_db
def test_scatter_gather_global_sorting_and_pagination(routed_env):
    strat = get_strategy("hash", shard_names=TEST_SHARDS)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)

    router = QueryRouter(cfg=TEST_CFG)
    full_res = router.execute(
        QueryRequest(query_type="orders_search", sort_by="total_amount", sort_desc=True, limit=40, offset=0),
        conn=routed_env,
    )
    page_res = router.execute(
        QueryRequest(query_type="orders_search", sort_by="total_amount", sort_desc=True, limit=5, offset=4),
        conn=routed_env,
    )

    assert page_res.explanation.execution_mode == "scatter_gather"
    assert page_res.explanation.shards_contacted == 4
    assert [r["order_id"] for r in page_res.rows] == [r["order_id"] for r in full_res.rows[4:9]]


@requires_db
def test_scatter_gather_product_reaggregation_matches_source(routed_env):
    strat = get_strategy("range", shard_names=TEST_SHARDS, min_id=1, max_id=8)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)

    router = QueryRouter(cfg=TEST_CFG)
    res = router.execute(
        QueryRequest(query_type="product_sales_summary", sort_by="total_revenue", sort_desc=True, limit=12),
        conn=routed_env,
    )
    assert res.explanation.execution_mode == "scatter_gather"
    assert res.explanation.shards_contacted == 4

    # Compare against ground-truth unsharded source query
    expected = routed_env.execute(
        f"""
        SELECT product_id, SUM(quantity)::bigint AS units_sold,
               SUM(quantity * unit_price)::numeric(14,2) AS total_revenue
        FROM {TEST_CFG.source_schema}.order_items
        GROUP BY product_id
        ORDER BY total_revenue DESC, product_id ASC
        """
    ).fetchall()
    got_map = {r["product_id"]: (r["units_sold"], r["total_revenue"]) for r in res.rows}
    exp_map = {r[0]: (r[1], r[2]) for r in expected}
    assert got_map == exp_map


@requires_db
def test_unknown_branch_and_empty_results(routed_env):
    strat = get_strategy("hash", shard_names=TEST_SHARDS)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)
    router = QueryRouter(cfg=TEST_CFG)

    with pytest.raises(UnknownBranchError, match="9999"):
        router.execute(QueryRequest(query_type="orders_search", branch_id=9999), conn=routed_env)

    empty_res = router.execute(
        QueryRequest(query_type="inventory_lookup", branch_id=1, product_id=999999),
        conn=routed_env,
    )
    assert empty_res.rows == []
    assert empty_res.explanation.shards_contacted == 1


@requires_db
def test_partial_shard_failure_raises_explicitly(routed_env):
    strat = get_strategy("hash", shard_names=TEST_SHARDS)
    distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=routed_env)

    def flaky_executor(conn, shard_name, query, params):
        if shard_name == "rt_shard_3":
            raise RuntimeError("simulated shard_3 timeout")
        return _default_executor(conn, shard_name, query, params)

    router = QueryRouter(cfg=TEST_CFG, executor=flaky_executor)
    with pytest.raises(ShardExecutionError) as exc_info:
        router.execute(QueryRequest(query_type="orders_search", limit=5), conn=routed_env)

    assert "rt_shard_3" in exc_info.value.failed_shards
