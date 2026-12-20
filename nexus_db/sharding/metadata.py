"""Shard placement metadata stored in `nexus_meta` (keeps `public` untouched)."""

from __future__ import annotations

import psycopg
from psycopg import sql

from nexus_db.sharding.config import ShardConfig


def ensure_meta_tables(conn: psycopg.Connection, cfg: ShardConfig) -> None:
    """Create the metadata schema and placement tables if missing."""
    meta = sql.Identifier(cfg.meta_schema)
    conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(meta))
    conn.execute(
        sql.SQL(
            """
            CREATE TABLE IF NOT EXISTS {}.shard_runs (
                run_id       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                strategy     VARCHAR(20) NOT NULL,
                description  TEXT NOT NULL,
                num_shards   INTEGER NOT NULL,
                created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        ).format(meta)
    )
    conn.execute(
        sql.SQL(
            """
            CREATE TABLE IF NOT EXISTS {}.branch_placement (
                branch_id    INTEGER PRIMARY KEY,
                shard_name   VARCHAR(40) NOT NULL,
                strategy     VARCHAR(20) NOT NULL,
                assigned_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        ).format(meta)
    )


def save_placement(
    conn: psycopg.Connection,
    cfg: ShardConfig,
    strategy_name: str,
    description: str,
    mapping: dict[str, list[int]],
) -> None:
    """Record the active strategy and branch-to-shard placement."""
    ensure_meta_tables(conn, cfg)
    meta = sql.Identifier(cfg.meta_schema)

    conn.execute(
        sql.SQL("INSERT INTO {}.shard_runs (strategy, description, num_shards) VALUES (%s, %s, %s)").format(meta),
        (strategy_name, description, len(cfg.shard_names)),
    )
    conn.execute(sql.SQL("TRUNCATE TABLE {}.branch_placement").format(meta))

    rows = [
        (bid, shard_name, strategy_name)
        for shard_name, branch_ids in mapping.items()
        for bid in branch_ids
    ]
    with conn.cursor() as cur:
        cur.executemany(
            sql.SQL("INSERT INTO {}.branch_placement (branch_id, shard_name, strategy) VALUES (%s, %s, %s)").format(meta),
            rows,
        )


def load_placement(conn: psycopg.Connection, cfg: ShardConfig) -> list[dict]:
    """Return all rows from `branch_placement` ordered by branch_id."""
    meta = sql.Identifier(cfg.meta_schema)
    return conn.execute(
        sql.SQL("SELECT branch_id, shard_name, strategy, assigned_at FROM {}.branch_placement ORDER BY branch_id").format(
            meta
        )
    ).fetchall()


def load_active_placement_map(conn: psycopg.Connection, cfg: ShardConfig) -> tuple[str, dict[int, str]]:
    """Return (active_strategy_name, {branch_id: shard_name}) from `nexus_meta`."""
    meta = sql.Identifier(cfg.meta_schema)
    run_row = conn.execute(
        sql.SQL("SELECT strategy FROM {}.shard_runs ORDER BY run_id DESC LIMIT 1").format(meta)
    ).fetchone()
    if run_row is None:
        raise RuntimeError("No active shard placement found in metadata. Run `scripts.shard_data` first.")
    strategy_name = str(run_row["strategy"] if isinstance(run_row, dict) else run_row[0])

    rows = load_placement(conn, cfg)
    if not rows:
        raise RuntimeError("Shard placement table is empty. Run `scripts.shard_data` first.")

    placement = {
        int(r["branch_id"] if isinstance(r, dict) else r[0]): str(
            r["shard_name"] if isinstance(r, dict) else r[1]
        )
        for r in rows
    }
    return strategy_name, placement
