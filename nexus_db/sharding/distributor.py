"""Distribute data from `public` into logical shards (`shard_1`..`shard_4`)."""

from __future__ import annotations

import psycopg
from psycopg import sql

from nexus_db.database.connection import get_connection
from nexus_db.sharding.config import ShardConfig
from nexus_db.sharding.metadata import save_placement
from nexus_db.sharding.schema import (
    create_all_shard_schemas,
    drop_shard_schemas,
    shard_has_data,
)
from nexus_db.sharding.strategies import ShardingStrategy


def _distribute_with_conn(
    conn: psycopg.Connection,
    strategy: ShardingStrategy,
    cfg: ShardConfig,
    replace: bool = False,
) -> dict[str, list[int]]:
    existing = [s for s in cfg.shard_names if shard_has_data(conn, s)]
    if existing:
        if not replace:
            raise RuntimeError(
                f"Existing shard data found in {existing}. Pass --replace to rebuild shards safely."
            )
        drop_shard_schemas(conn, cfg)

    src = sql.Identifier(cfg.source_schema)
    rows = conn.execute(sql.SQL("SELECT branch_id FROM {}.branches ORDER BY branch_id").format(src)).fetchall()
    branch_ids = [int(r["branch_id"] if isinstance(r, dict) else r[0]) for r in rows]
    if not branch_ids:
        raise RuntimeError(f"No branches found in '{cfg.source_schema}.branches'. Run Task 3 generator first.")

    create_all_shard_schemas(conn, cfg)
    mapping = strategy.map_branches(branch_ids)

    for shard_name in cfg.shard_names:
        dst = sql.Identifier(shard_name)
        assigned_ids = mapping[shard_name]

        # Replicate reference tables (branches & products) into every shard
        conn.execute(
            sql.SQL(
                """
                INSERT INTO {dst}.branches
                    (branch_id, branch_code, name, city, region, opened_on, is_active, created_at)
                SELECT branch_id, branch_code, name, city, region, opened_on, is_active, created_at
                FROM {src}.branches
                """
            ).format(dst=dst, src=src)
        )
        conn.execute(
            sql.SQL(
                """
                INSERT INTO {dst}.products
                    (product_id, sku, name, category, unit_price, is_active, created_at)
                SELECT product_id, sku, name, category, unit_price, is_active, created_at
                FROM {src}.products
                """
            ).format(dst=dst, src=src)
        )

        if not assigned_ids:
            continue

        # Distribute sharded tables by branch_id
        conn.execute(
            sql.SQL(
                """
                INSERT INTO {dst}.inventory (branch_id, product_id, quantity, reorder_level, updated_at)
                SELECT branch_id, product_id, quantity, reorder_level, updated_at
                FROM {src}.inventory
                WHERE branch_id = ANY(%s)
                """
            ).format(dst=dst, src=src),
            (assigned_ids,),
        )
        conn.execute(
            sql.SQL(
                """
                INSERT INTO {dst}.orders
                    (branch_id, order_id, customer_name, customer_email, status, order_date, total_amount)
                SELECT branch_id, order_id, customer_name, customer_email, status, order_date, total_amount
                FROM {src}.orders
                WHERE branch_id = ANY(%s)
                """
            ).format(dst=dst, src=src),
            (assigned_ids,),
        )
        conn.execute(
            sql.SQL(
                """
                INSERT INTO {dst}.order_items (branch_id, order_id, line_no, product_id, quantity, unit_price)
                SELECT branch_id, order_id, line_no, product_id, quantity, unit_price
                FROM {src}.order_items
                WHERE branch_id = ANY(%s)
                """
            ).format(dst=dst, src=src),
            (assigned_ids,),
        )
        # Advance identity sequences so future inserts (e.g. retail checkout) do not collide
        conn.execute(
            sql.SQL(
                "SELECT setval(pg_get_serial_sequence(%s, 'product_id'), "
                "COALESCE((SELECT MAX(product_id) FROM {dst}.products), 0) + 1, false)"
            ).format(dst=dst),
            (f"{shard_name}.products",),
        )
        conn.execute(
            sql.SQL(
                "SELECT setval(pg_get_serial_sequence(%s, 'order_id'), "
                "COALESCE((SELECT MAX(order_id) FROM {dst}.orders), 0) + 1, false)"
            ).format(dst=dst),
            (f"{shard_name}.orders",),
        )

    save_placement(conn, cfg, strategy.name, strategy.describe(), mapping)
    return mapping


def distribute_shards(
    strategy: ShardingStrategy,
    cfg: ShardConfig | None = None,
    replace: bool = False,
    conn: psycopg.Connection | None = None,
) -> dict[str, list[int]]:
    """Create logical shards and distribute data inside a single transaction."""
    cfg = cfg or ShardConfig()
    if conn is not None:
        return _distribute_with_conn(conn, strategy, cfg, replace=replace)
    with get_connection() as managed_conn:
        return _distribute_with_conn(managed_conn, strategy, cfg, replace=replace)
