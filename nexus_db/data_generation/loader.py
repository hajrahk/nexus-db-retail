"""Efficient PostgreSQL batch loader and integrity validator."""

from __future__ import annotations

from typing import Callable

import psycopg

from nexus_db.data_generation.config import GenerationConfig
from nexus_db.data_generation.generator import ProductMeta, RetailDatasetGenerator
from nexus_db.database.connection import get_connection

ProgressCallback = Callable[[str, int, int], None]

TABLES = ("branches", "products", "inventory", "orders", "order_items")


def get_table_counts(conn: psycopg.Connection) -> dict[str, int]:
    """Return current row counts for all 5 tables."""
    counts: dict[str, int] = {}
    for table in TABLES:
        # Table names come from the fixed TABLES tuple above.
        row = conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()
        counts[table] = int(row["c"] if isinstance(row, dict) else row[0])
    return counts


def truncate_all(conn: psycopg.Connection) -> None:
    """Empty all tables and reset identity sequences."""
    conn.execute("TRUNCATE TABLE order_items, orders, inventory, products, branches RESTART IDENTITY CASCADE")


def _insert_with_conn(
    conn: psycopg.Connection,
    cfg: GenerationConfig,
    progress_cb: ProgressCallback | None = None,
) -> dict[str, int]:
    existing = get_table_counts(conn)
    if any(existing.values()):
        if not cfg.truncate:
            non_empty = {k: v for k, v in existing.items() if v > 0}
            raise RuntimeError(
                f"Database is not empty ({non_empty}). Re-run with --truncate to replace existing data safely."
            )
        truncate_all(conn)

    gen = RetailDatasetGenerator(cfg)

    # 1. Branches
    branches = gen.generate_branches()
    with conn.cursor().copy(
        "COPY branches (branch_id, branch_code, name, city, region, opened_on, is_active) FROM STDIN"
    ) as copy:
        for b in branches:
            copy.write_row((b.branch_id, b.branch_code, b.name, b.city, b.region, b.opened_on, b.is_active))
    if progress_cb:
        progress_cb("branches", len(branches), len(branches))

    # 2. Products (unnest returns generated product_id values in insertion order)
    prod_rows, demand_weights, is_promo = gen.generate_products()
    skus, names, cats, prices, actives = zip(*prod_rows)
    returned_prods = conn.execute(
        """
        INSERT INTO products (sku, name, category, unit_price, is_active)
        SELECT * FROM unnest(%s::varchar[], %s::varchar[], %s::varchar[], %s::numeric[], %s::boolean[])
        RETURNING product_id, unit_price
        """,
        (list(skus), list(names), list(cats), list(prices), list(actives)),
    ).fetchall()

    products: list[ProductMeta] = []
    for idx, row in enumerate(returned_prods):
        pid = row["product_id"] if isinstance(row, dict) else row[0]
        price = row["unit_price"] if isinstance(row, dict) else row[1]
        products.append(
            ProductMeta(
                product_id=int(pid),
                unit_price=price,
                demand_weight=float(demand_weights[idx]),
                is_promo=bool(is_promo[idx]),
            )
        )
    if progress_cb:
        progress_cb("products", len(products), len(products))

    # 3. Inventory (all branch x product combinations)
    inv_rows = gen.generate_inventory_rows(branches, products)
    with conn.cursor().copy(
        "COPY inventory (branch_id, product_id, quantity, reorder_level, updated_at) FROM STDIN"
    ) as copy:
        for row in inv_rows:
            copy.write_row(row)
    if progress_cb:
        progress_cb("inventory", len(inv_rows), len(inv_rows))

    # 4. Orders & Order Items in batches
    total_orders = cfg.orders
    total_items = 0
    orders_done = 0

    while orders_done < total_orders:
        batch_count = min(cfg.batch_size, total_orders - orders_done)
        order_rows, items_per_order = gen.generate_order_batch(batch_count, branches, products)

        b_ids, c_names, c_emails, statuses, o_dates, totals = zip(*order_rows)
        returned_orders = conn.execute(
            """
            INSERT INTO orders (branch_id, customer_name, customer_email, status, order_date, total_amount)
            SELECT * FROM unnest(
                %s::int[], %s::varchar[], %s::varchar[], %s::varchar[], %s::timestamptz[], %s::numeric[]
            )
            RETURNING order_id
            """,
            (list(b_ids), list(c_names), list(c_emails), list(statuses), list(o_dates), list(totals)),
        ).fetchall()

        with conn.cursor().copy(
            "COPY order_items (branch_id, order_id, line_no, product_id, quantity, unit_price) FROM STDIN"
        ) as copy:
            for ord_row, items in zip(returned_orders, items_per_order):
                oid = int(ord_row["order_id"] if isinstance(ord_row, dict) else ord_row[0])
                for branch_id, line_no, product_id, qty, unit_price in items:
                    copy.write_row((branch_id, oid, line_no, product_id, qty, unit_price))
                    total_items += 1

        orders_done += batch_count
        if progress_cb:
            progress_cb("orders", orders_done, total_orders)

    return {
        "branches": len(branches),
        "products": len(products),
        "inventory": len(inv_rows),
        "orders": total_orders,
        "order_items": total_items,
    }


def populate_database(
    cfg: GenerationConfig,
    progress_cb: ProgressCallback | None = None,
    conn: psycopg.Connection | None = None,
) -> dict[str, int]:
    """Generate and insert the dataset. Uses a single transaction."""
    if conn is not None:
        return _insert_with_conn(conn, cfg, progress_cb=progress_cb)
    with get_connection() as managed_conn:
        return _insert_with_conn(managed_conn, cfg, progress_cb=progress_cb)


def _validate_with_conn(conn: psycopg.Connection) -> dict[str, object]:
    counts = get_table_counts(conn)
    expected_inv = counts["branches"] * counts["products"]

    def _scalar(sql: str) -> int:
        row = conn.execute(sql).fetchone()
        return int(next(iter(row.values())) if isinstance(row, dict) else row[0])

    orphan_items = _scalar(
        """
        SELECT COUNT(*) FROM order_items oi
        LEFT JOIN orders o ON o.branch_id = oi.branch_id AND o.order_id = oi.order_id
        WHERE o.order_id IS NULL
        """
    )
    mismatched_totals = _scalar(
        """
        SELECT COUNT(*) FROM (
            SELECT o.branch_id, o.order_id, o.total_amount,
                   COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS calc_total
            FROM orders o
            LEFT JOIN order_items oi ON oi.branch_id = o.branch_id AND oi.order_id = o.order_id
            GROUP BY o.branch_id, o.order_id, o.total_amount
            HAVING ABS(o.total_amount - COALESCE(SUM(oi.quantity * oi.unit_price), 0)) > 0.01
        ) t
        """
    )
    negative_stock = _scalar("SELECT COUNT(*) FROM inventory WHERE quantity < 0 OR reorder_level < 0")
    invalid_status = _scalar(
        "SELECT COUNT(*) FROM orders WHERE status NOT IN ('pending','paid','shipped','delivered','cancelled')"
    )

    ok = (
        counts["inventory"] == expected_inv
        and orphan_items == 0
        and mismatched_totals == 0
        and negative_stock == 0
        and invalid_status == 0
    )
    return {
        "ok": ok,
        "counts": counts,
        "expected_inventory": expected_inv,
        "orphan_order_items": orphan_items,
        "mismatched_order_totals": mismatched_totals,
        "negative_stock_rows": negative_stock,
        "invalid_status_rows": invalid_status,
    }


def validate_database(conn: psycopg.Connection | None = None) -> dict[str, object]:
    """Run integrity and count checks against PostgreSQL."""
    if conn is not None:
        return _validate_with_conn(conn)
    with get_connection() as managed_conn:
        return _validate_with_conn(managed_conn)
