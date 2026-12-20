"""Shard distribution statistics across `shard_1`..`shard_4`."""

from __future__ import annotations

import psycopg
from psycopg import sql

from nexus_db.database.connection import get_connection
from nexus_db.sharding.config import ALL_TABLES, ShardConfig


def _count(conn: psycopg.Connection, schema_name: str, table_name: str) -> int:
    row = conn.execute(
        sql.SQL("SELECT COUNT(*) AS c FROM {}.{}").format(sql.Identifier(schema_name), sql.Identifier(table_name))
    ).fetchone()
    return int(row["c"] if isinstance(row, dict) else row[0])


def get_shard_stats(cfg: ShardConfig | None = None, conn: psycopg.Connection | None = None) -> dict[str, object]:
    """Collect row counts per shard and source totals."""
    cfg = cfg or ShardConfig()

    def _collect(c: psycopg.Connection) -> dict[str, object]:
        source_counts = {t: _count(c, cfg.source_schema, t) for t in ALL_TABLES}
        shards: dict[str, dict[str, int]] = {}
        for s in cfg.shard_names:
            shards[s] = {t: _count(c, s, t) for t in ALL_TABLES}
        return {"source": source_counts, "shards": shards}

    if conn is not None:
        return _collect(conn)
    with get_connection() as managed:
        return _collect(managed)
