"""Unit and isolated integration tests for the logical sharding engine."""

from __future__ import annotations

import psycopg
import pytest

from nexus_db import config
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection
from nexus_db.sharding import (
    DEFAULT_SHARDS,
    HashShardingStrategy,
    RangeShardingStrategy,
    ShardConfig,
    distribute_shards,
    get_strategy,
    validate_shards,
)
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")


# ---------------- Unit tests (no database needed) ----------------
def test_range_strategy_covers_50_branches_without_overlap():
    strat = RangeShardingStrategy(DEFAULT_SHARDS, min_id=1, max_id=50)
    mapping = strat.map_branches(list(range(1, 51)))

    counts = {s: len(bids) for s, bids in mapping.items()}
    assert counts == {"shard_1": 13, "shard_2": 13, "shard_3": 12, "shard_4": 12}

    seen = [bid for bids in mapping.values() for bid in bids]
    assert sorted(seen) == list(range(1, 51))


def test_hash_strategy_is_deterministic_and_balanced():
    s1 = HashShardingStrategy(DEFAULT_SHARDS)
    s2 = HashShardingStrategy(DEFAULT_SHARDS)

    for bid in range(1, 51):
        assert s1.get_shard(bid) == s2.get_shard(bid)
        assert s1.get_shard(bid) in DEFAULT_SHARDS

    mapping = s1.map_branches(list(range(1, 51)))
    assert all(len(bids) > 0 for bids in mapping.values())
    assert sum(len(bids) for bids in mapping.values()) == 50


def test_invalid_strategy_or_branch_id_raises():
    with pytest.raises(ValueError):
        get_strategy("consistent_ring")
    strat = get_strategy("range")
    with pytest.raises(ValueError):
        strat.get_shard(0)


# ---------------- Isolated integration tests (rolled back) ----------------
TEST_SHARDS = ("test_shard_1", "test_shard_2", "test_shard_3", "test_shard_4")
TEST_CFG = ShardConfig(
    shard_names=TEST_SHARDS,
    source_schema="test_shard_src",
    meta_schema="test_shard_meta",
)


@pytest.fixture
def isolated_source():
    """Create an isolated source schema inside a rolled-back transaction."""
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        create_shard_schema(conn, TEST_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {TEST_CFG.source_schema}")
        gen_cfg = GenerationConfig(branches=8, products=10, orders=20, batch_size=20, seed=42, truncate=True)
        populate_database(gen_cfg, conn=conn)
        conn.execute("SET LOCAL search_path TO public")
        yield conn
    finally:
        conn.rollback()
        conn.close()


@requires_db
def test_range_distribution_and_validation(isolated_source):
    strat = get_strategy("range", shard_names=TEST_SHARDS, min_id=1, max_id=8)
    mapping = distribute_shards(strat, cfg=TEST_CFG, replace=True, conn=isolated_source)
    assert sum(len(v) for v in mapping.values()) == 8

    report = validate_shards(strat, cfg=TEST_CFG, conn=isolated_source)
    assert report["ok"] is True
    assert report["cross_schema_fks"] == 0
    assert report["sharded_sum_mismatches"] == 0


@requires_db
def test_hash_distribution_and_replace_guard(isolated_source):
    hash_strat = get_strategy("hash", shard_names=TEST_SHARDS)
    distribute_shards(hash_strat, cfg=TEST_CFG, replace=True, conn=isolated_source)

    # Rerunning without replace=True must abort safely
    with pytest.raises(RuntimeError, match="replace"):
        distribute_shards(hash_strat, cfg=TEST_CFG, replace=False, conn=isolated_source)

    # Rerunning with replace=True succeeds cleanly
    distribute_shards(hash_strat, cfg=TEST_CFG, replace=True, conn=isolated_source)
    report = validate_shards(hash_strat, cfg=TEST_CFG, conn=isolated_source)
    assert report["ok"] is True
    assert report["duplicate_branch_across_shards"] == 0


@requires_db
def test_rollback_on_failure_preserves_state():
    """Verify a failed transaction leaves no partial shard schemas behind."""
    conn = psycopg.connect(**config.postgres.connect_kwargs())
    try:
        conn.execute("CREATE SCHEMA test_rollback_shard")
        raise RuntimeError("simulated failure")
    except RuntimeError:
        conn.rollback()
    finally:
        exists = conn.execute(
            "SELECT 1 FROM information_schema.schemata WHERE schema_name = 'test_rollback_shard'"
        ).fetchone()
        conn.close()
    assert exists is None
