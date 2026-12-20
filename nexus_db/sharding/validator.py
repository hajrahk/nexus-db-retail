"""Validation utilities for logical shard completeness and integrity."""

from __future__ import annotations

import psycopg
from psycopg import sql

from nexus_db.database.connection import get_connection
from nexus_db.sharding.config import REFERENCE_TABLES, SHARDED_TABLES, ShardConfig
from nexus_db.sharding.metadata import load_placement
from nexus_db.sharding.stats import get_shard_stats
from nexus_db.sharding.strategies import ShardingStrategy


def _validate_with_conn(
    conn: psycopg.Connection,
    strategy: ShardingStrategy,
    cfg: ShardConfig,
) -> dict[str, object]:
    src = sql.Identifier(cfg.source_schema)
    source_branch_rows = conn.execute(
        sql.SQL("SELECT branch_id FROM {}.branches ORDER BY branch_id").format(src)
    ).fetchall()
    source_branches = [int(r["branch_id"] if isinstance(r, dict) else r[0]) for r in source_branch_rows]

    # 1. Placement metadata coverage
    placement = load_placement(conn, cfg)
    placed_ids = [int(r["branch_id"] if isinstance(r, dict) else r[0]) for r in placement]
    missing_branches = sorted(set(source_branches) - set(placed_ids))
    extra_branches = sorted(set(placed_ids) - set(source_branches))
    duplicate_placements = len(placed_ids) - len(set(placed_ids))

    # 2. Check every sharded table's rows belong to the shard dictated by strategy,
    #    and no branch_id appears in more than one shard.
    wrong_shard_rows = 0
    seen_branches: dict[str, set[int]] = {t: set() for t in SHARDED_TABLES}
    duplicate_branch_across_shards = 0

    for shard_name in cfg.shard_names:
        expected_branches = {b for b in source_branches if strategy.get_shard(b) == shard_name}
        for table in SHARDED_TABLES:
            rows = conn.execute(
                sql.SQL("SELECT DISTINCT branch_id FROM {}.{}").format(
                    sql.Identifier(shard_name), sql.Identifier(table)
                )
            ).fetchall()
            present = {int(r["branch_id"] if isinstance(r, dict) else r[0]) for r in rows}
            if not present.issubset(expected_branches):
                wrong_shard_rows += 1
            overlap = seen_branches[table] & present
            duplicate_branch_across_shards += len(overlap)
            seen_branches[table].update(present)

    # 3. Check counts: reference tables replicated, sharded tables sum to source
    stats = get_shard_stats(cfg=cfg, conn=conn)
    source_counts: dict[str, int] = stats["source"]  # type: ignore[assignment]
    shard_counts: dict[str, dict[str, int]] = stats["shards"]  # type: ignore[assignment]

    ref_mismatches = 0
    for s in cfg.shard_names:
        for t in REFERENCE_TABLES:
            if shard_counts[s][t] != source_counts[t]:
                ref_mismatches += 1

    sharded_sum_mismatches = 0
    for t in SHARDED_TABLES:
        total_in_shards = sum(shard_counts[s][t] for s in cfg.shard_names)
        if total_in_shards != source_counts[t]:
            sharded_sum_mismatches += 1

    # 4. Check all FKs inside each shard point to the same shard schema (never `public`)
    cross_schema_fks = conn.execute(
        """
        SELECT COUNT(*) AS c
        FROM pg_constraint c
        JOIN pg_namespace src_ns ON src_ns.oid = c.connamespace
        JOIN pg_class ref_cl ON ref_cl.oid = c.confrelid
        JOIN pg_namespace ref_ns ON ref_ns.oid = ref_cl.relnamespace
        WHERE c.contype = 'f'
          AND src_ns.nspname = ANY(%s)
          AND src_ns.nspname <> ref_ns.nspname
        """,
        (list(cfg.shard_names),),
    ).fetchone()
    cross_fk_count = int(cross_schema_fks["c"] if isinstance(cross_schema_fks, dict) else cross_schema_fks[0])

    ok = (
        not missing_branches
        and not extra_branches
        and duplicate_placements == 0
        and wrong_shard_rows == 0
        and duplicate_branch_across_shards == 0
        and ref_mismatches == 0
        and sharded_sum_mismatches == 0
        and cross_fk_count == 0
    )

    return {
        "ok": ok,
        "missing_branches": missing_branches,
        "extra_branches": extra_branches,
        "duplicate_placements": duplicate_placements,
        "wrong_shard_rows": wrong_shard_rows,
        "duplicate_branch_across_shards": duplicate_branch_across_shards,
        "reference_count_mismatches": ref_mismatches,
        "sharded_sum_mismatches": sharded_sum_mismatches,
        "cross_schema_fks": cross_fk_count,
        "stats": stats,
    }


def validate_shards(
    strategy: ShardingStrategy,
    cfg: ShardConfig | None = None,
    conn: psycopg.Connection | None = None,
) -> dict[str, object]:
    """Validate logical shards against the source schema and strategy."""
    cfg = cfg or ShardConfig()
    if conn is not None:
        return _validate_with_conn(conn, strategy, cfg)
    with get_connection() as managed:
        return _validate_with_conn(managed, strategy, cfg)
