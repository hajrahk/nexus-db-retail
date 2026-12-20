"""Intelligent single-shard query router and scatter-gather coordinator."""

from __future__ import annotations

import time
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Callable

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from nexus_db.caching.keys import QUERY_TABLE_DEPENDENCIES, build_cache_key
from nexus_db.caching.manager import CacheManager
from nexus_db.database.connection import get_connection

if TYPE_CHECKING:
    from nexus_db.optimizer.monitor import WorkloadMonitor
from nexus_db.sharding.config import ShardConfig
from nexus_db.sharding.metadata import load_active_placement_map
from nexus_db.sharding.query_models import (
    QueryRequest,
    QueryResult,
    RoutingExplanation,
    ShardExecutionError,
    UnknownBranchError,
)

ShardExecutor = Callable[[psycopg.Connection, str, sql.Composed, list[Any]], list[dict[str, Any]]]

_INTENT_LABELS: dict[str, str] = {
    "inventory_lookup": "Look up branch/product inventory levels",
    "orders_search": "Search customer orders",
    "branch_sales_summary": "Summarize order volume and revenue per branch",
    "product_sales_summary": "Summarize units sold and revenue per product",
    "reference_products": "Query replicated product catalog",
}


def _default_executor(
    conn: psycopg.Connection,
    _shard_name: str,
    query: sql.Composed,
    params: list[Any],
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, params).fetchall()


def _build_shard_sql(
    shard_name: str,
    req: QueryRequest,
    is_scatter: bool,
) -> tuple[sql.Composed, list[Any]]:
    """Build parameterized SQL for one shard. Never interpolates user values."""
    s = sql.Identifier(shard_name)
    direction = sql.SQL("DESC") if req.sort_desc else sql.SQL("ASC")
    sort_col = sql.Identifier(req.effective_sort_by)
    fetch_limit = (req.offset + req.limit) if is_scatter else req.limit
    shard_offset = 0 if is_scatter else req.offset

    where_clauses: list[sql.Composed] = []
    params: list[Any] = []

    if req.query_type == "inventory_lookup":
        if req.branch_id is not None:
            where_clauses.append(sql.SQL("i.branch_id = %s"))
            params.append(req.branch_id)
        if req.product_id is not None:
            where_clauses.append(sql.SQL("i.product_id = %s"))
            params.append(req.product_id)
        if req.category is not None:
            where_clauses.append(sql.SQL("p.category = %s"))
            params.append(req.category)
        if req.search:
            where_clauses.append(sql.SQL("(p.name ILIKE %s OR p.sku ILIKE %s)"))
            like = f"%{req.search.strip()}%"
            params.extend([like, like])
        if req.low_stock_only:
            where_clauses.append(sql.SQL("i.quantity <= i.reorder_level"))

        where_sql = (
            sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_clauses) if where_clauses else sql.SQL("")
        )
        sort_expr = {
            "quantity": sql.SQL("i.quantity"),
            "updated_at": sql.SQL("i.updated_at"),
            "product_id": sql.SQL("i.product_id"),
            "branch_id": sql.SQL("i.branch_id"),
            "unit_price": sql.SQL("p.unit_price"),
            "name": sql.SQL("p.name"),
        }[req.effective_sort_by]

        query = sql.SQL(
            """
            SELECT i.branch_id, b.branch_code, b.city, i.product_id, p.sku, p.name AS product_name,
                   p.category, p.unit_price, p.is_active, i.quantity, i.reorder_level, i.updated_at
            FROM {s}.inventory i
            JOIN {s}.branches b ON b.branch_id = i.branch_id
            JOIN {s}.products p ON p.product_id = i.product_id
            {where}
            ORDER BY {sort_expr} {dir}, i.branch_id ASC, i.product_id ASC
            LIMIT %s OFFSET %s
            """
        ).format(s=s, where=where_sql, sort_expr=sort_expr, dir=direction)
        params.extend([fetch_limit, shard_offset])
        return query, params

    if req.query_type == "orders_search":
        if req.branch_id is not None:
            where_clauses.append(sql.SQL("o.branch_id = %s"))
            params.append(req.branch_id)
        if req.status is not None:
            where_clauses.append(sql.SQL("o.status = %s"))
            params.append(req.status)
        if req.date_from is not None:
            where_clauses.append(sql.SQL("o.order_date >= %s"))
            params.append(req.date_from)
        if req.date_to is not None:
            where_clauses.append(sql.SQL("o.order_date <= %s"))
            params.append(req.date_to)

        where_sql = (
            sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_clauses) if where_clauses else sql.SQL("")
        )
        sort_expr = {
            "order_date": sql.SQL("o.order_date"),
            "total_amount": sql.SQL("o.total_amount"),
            "order_id": sql.SQL("o.order_id"),
        }[req.effective_sort_by]

        query = sql.SQL(
            """
            SELECT o.branch_id, o.order_id, o.customer_name, o.status, o.order_date, o.total_amount
            FROM {s}.orders o
            {where}
            ORDER BY {sort_expr} {dir}, o.order_id ASC
            LIMIT %s OFFSET %s
            """
        ).format(s=s, where=where_sql, sort_expr=sort_expr, dir=direction)
        params.extend([fetch_limit, shard_offset])
        return query, params

    if req.query_type == "branch_sales_summary":
        if req.branch_id is not None:
            where_clauses.append(sql.SQL("o.branch_id = %s"))
            params.append(req.branch_id)
        if req.status is not None:
            where_clauses.append(sql.SQL("o.status = %s"))
            params.append(req.status)
        if req.date_from is not None:
            where_clauses.append(sql.SQL("o.order_date >= %s"))
            params.append(req.date_from)
        if req.date_to is not None:
            where_clauses.append(sql.SQL("o.order_date <= %s"))
            params.append(req.date_to)

        where_sql = (
            sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_clauses) if where_clauses else sql.SQL("")
        )
        query = sql.SQL(
            """
            SELECT o.branch_id, b.branch_code, b.city,
                   COUNT(*)::bigint AS order_count,
                   COALESCE(SUM(o.total_amount), 0)::numeric(14,2) AS total_revenue
            FROM {s}.orders o
            JOIN {s}.branches b ON b.branch_id = o.branch_id
            {where}
            GROUP BY o.branch_id, b.branch_code, b.city
            ORDER BY {sort_col} {dir}, o.branch_id ASC
            LIMIT %s OFFSET %s
            """
        ).format(s=s, where=where_sql, sort_col=sort_col, dir=direction)
        params.extend([fetch_limit, shard_offset])
        return query, params

    if req.query_type == "product_sales_summary":
        if req.branch_id is not None:
            where_clauses.append(sql.SQL("oi.branch_id = %s"))
            params.append(req.branch_id)
        if req.product_id is not None:
            where_clauses.append(sql.SQL("oi.product_id = %s"))
            params.append(req.product_id)
        if req.category is not None:
            where_clauses.append(sql.SQL("p.category = %s"))
            params.append(req.category)
        if req.date_from is not None:
            where_clauses.append(sql.SQL("o.order_date >= %s"))
            params.append(req.date_from)
        if req.date_to is not None:
            where_clauses.append(sql.SQL("o.order_date <= %s"))
            params.append(req.date_to)

        where_sql = (
            sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_clauses) if where_clauses else sql.SQL("")
        )
        # During scatter-gather, fetch all matching product partials so coordinator re-aggregation is exact.
        limit_clause = sql.SQL("") if is_scatter else sql.SQL("LIMIT %s OFFSET %s")
        query = sql.SQL(
            """
            SELECT oi.product_id, p.sku, p.name AS product_name, p.category,
                   COALESCE(SUM(oi.quantity), 0)::bigint AS units_sold,
                   COALESCE(SUM(oi.quantity * oi.unit_price), 0)::numeric(14,2) AS total_revenue
            FROM {s}.order_items oi
            JOIN {s}.orders o ON o.branch_id = oi.branch_id AND o.order_id = oi.order_id
            JOIN {s}.products p ON p.product_id = oi.product_id
            {where}
            GROUP BY oi.product_id, p.sku, p.name, p.category
            ORDER BY {sort_col} {dir}, oi.product_id ASC
            {limit_clause}
            """
        ).format(s=s, where=where_sql, sort_col=sort_col, dir=direction, limit_clause=limit_clause)
        if not is_scatter:
            params.extend([fetch_limit, shard_offset])
        return query, params

    # reference_products
    if req.product_id is not None:
        where_clauses.append(sql.SQL("product_id = %s"))
        params.append(req.product_id)
    if req.category is not None:
        where_clauses.append(sql.SQL("category = %s"))
        params.append(req.category)
    if req.search:
        where_clauses.append(sql.SQL("(name ILIKE %s OR sku ILIKE %s)"))
        like = f"%{req.search.strip()}%"
        params.extend([like, like])
    where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(where_clauses) if where_clauses else sql.SQL("")
    query = sql.SQL(
        """
        SELECT product_id, sku, name, category, unit_price, is_active
        FROM {s}.products
        {where}
        ORDER BY {sort_col} {dir}, product_id ASC
        LIMIT %s OFFSET %s
        """
    ).format(s=s, where=where_sql, sort_col=sort_col, dir=direction)
    params.extend([req.limit, req.offset])
    return query, params


def _merge_results(
    req: QueryRequest,
    per_shard_rows: dict[str, list[dict[str, Any]]],
    is_scatter: bool,
) -> tuple[list[dict[str, Any]], int]:
    """Merge, re-aggregate (if needed), globally sort, and paginate results."""
    if not is_scatter:
        rows = next(iter(per_shard_rows.values()), [])
        return rows, len(rows)

    all_rows = [row for rows in per_shard_rows.values() for row in rows]

    if req.query_type == "product_sales_summary":
        grouped: dict[int, dict[str, Any]] = {}
        for row in all_rows:
            pid = int(row["product_id"])
            if pid not in grouped:
                grouped[pid] = {
                    "product_id": pid,
                    "sku": row["sku"],
                    "product_name": row["product_name"],
                    "category": row["category"],
                    "units_sold": int(row["units_sold"]),
                    "total_revenue": Decimal(row["total_revenue"]),
                }
            else:
                grouped[pid]["units_sold"] += int(row["units_sold"])
                grouped[pid]["total_revenue"] += Decimal(row["total_revenue"])
        merged = list(grouped.values())
    else:
        merged = all_rows

    sort_key = req.effective_sort_by
    merged.sort(key=lambda r: r[sort_key], reverse=req.sort_desc)
    total_merged = len(merged)
    return merged[req.offset : req.offset + req.limit], total_merged


class QueryRouter:
    """Routes structured queries to a single shard or scatters across all shards."""

    def __init__(
        self,
        cfg: ShardConfig | None = None,
        executor: ShardExecutor | None = None,
        cache: CacheManager | None = None,
        monitor: WorkloadMonitor | None = None,
    ) -> None:
        self.cfg = cfg or ShardConfig()
        self._executor = executor or _default_executor
        self.cache = cache
        self.monitor = monitor

    def _safe_record(
        self,
        req: QueryRequest,
        *,
        duration_ms: float,
        cache_hit: bool,
        shards_contacted: int,
        selected_shards: tuple[str, ...],
        per_shard_durations_ms: dict[str, float] | None = None,
        success: bool = True,
        error_type: str | None = None,
    ) -> None:
        if self.monitor is None:
            return
        try:
            self.monitor.record(
                req,
                duration_ms=duration_ms,
                cache_hit=cache_hit,
                shards_contacted=shards_contacted,
                selected_shards=selected_shards,
                per_shard_durations_ms=per_shard_durations_ms,
                success=success,
                error_type=error_type,
            )
        except Exception:  # noqa: BLE001 - monitoring must never break query execution
            pass

    def _route_with_conn(
        self,
        conn: psycopg.Connection,
        req: QueryRequest,
        use_cache: bool = True,
    ) -> QueryResult:
        t_start = time.perf_counter()
        strategy_name, placement = load_active_placement_map(conn, self.cfg)

        if req.branch_id is not None:
            if req.branch_id not in placement:
                raise UnknownBranchError(
                    f"Unknown branch_id={req.branch_id}: not found in active shard placement."
                )
            target_shard = placement[req.branch_id]
            selected_shards = (target_shard,)
            execution_mode = "single_shard"
            reason = f"branch_id={req.branch_id} mapped to {target_shard} via active '{strategy_name}' strategy."
        elif req.query_type == "reference_products":
            selected_shards = (self.cfg.shard_names[0],)
            execution_mode = "single_shard"
            reason = (
                f"'products' is a replicated reference table; routed to {selected_shards[0]} only."
            )
        else:
            selected_shards = tuple(self.cfg.shard_names)
            execution_mode = "scatter_gather"
            reason = (
                f"No branch_id filter provided; scatter-gather executed across all "
                f"{len(selected_shards)} shards ({strategy_name} placement)."
            )

        is_scatter = execution_mode == "scatter_gather"
        per_shard_rows: dict[str, list[dict[str, Any]]] = {}
        per_shard_ms: dict[str, float] = {}
        failed_shards: dict[str, str] = {}

        for shard_name in selected_shards:
            query, params = _build_shard_sql(shard_name, req, is_scatter=is_scatter)
            t_shard = time.perf_counter()
            try:
                rows = self._executor(conn, shard_name, query, params)
                per_shard_rows[shard_name] = rows
            except Exception as exc:  # noqa: BLE001 - capture per-shard failure explicitly
                failed_shards[shard_name] = f"{type(exc).__name__}: {exc}"
            finally:
                per_shard_ms[shard_name] = round((time.perf_counter() - t_shard) * 1000.0, 2)

        if failed_shards:
            raise ShardExecutionError(
                f"Query aborted because {len(failed_shards)} shard(s) failed: {', '.join(failed_shards)}",
                failed_shards=failed_shards,
            )

        final_rows, total_merged = _merge_results(req, per_shard_rows, is_scatter=is_scatter)
        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

        explanation = RoutingExplanation(
            query_type=req.query_type,
            intent=_INTENT_LABELS[req.query_type],
            execution_mode=execution_mode,
            routing_strategy=strategy_name,
            selected_shards=selected_shards,
            shards_contacted=len(selected_shards),
            reason=reason,
            duration_ms=total_ms,
            per_shard_durations_ms=per_shard_ms,
            cache_hit=False,
        )
        result = QueryResult(rows=final_rows, total_merged_rows=total_merged, explanation=explanation)

        if self.cache is not None and use_cache and self.cache.config.enabled:
            self.cache.record_db_time(total_ms)
            cache_key = build_cache_key(req)
            self.cache.put(
                cache_key,
                result,
                tables=QUERY_TABLE_DEPENDENCIES[req.query_type],
            )
        elif self.cache is not None and not use_cache:
            self.cache.record_bypass()

        self._safe_record(
            req,
            duration_ms=total_ms,
            cache_hit=False,
            shards_contacted=len(selected_shards),
            selected_shards=selected_shards,
            per_shard_durations_ms=per_shard_ms,
            success=True,
        )
        return result

    def execute(
        self,
        req: QueryRequest,
        conn: psycopg.Connection | None = None,
        use_cache: bool = True,
    ) -> QueryResult:
        """Execute `req` (checking cache first if enabled) and return rows + explanation."""
        if self.cache is not None and use_cache and self.cache.config.enabled:
            cache_key = build_cache_key(req)
            cached, hit, cache_ms = self.cache.get(cache_key)
            if hit and cached is not None:
                cached_exp = replace(
                    cached.explanation,
                    cache_hit=True,
                    duration_ms=cache_ms,
                    shards_contacted=0,
                    per_shard_durations_ms={},
                    reason=f"Cache hit ({self.cache.get_stats().active_policy}); {cached.explanation.reason}",
                )
                self._safe_record(
                    req,
                    duration_ms=cache_ms,
                    cache_hit=True,
                    shards_contacted=0,
                    selected_shards=(),
                    success=True,
                )
                return QueryResult(
                    rows=cached.rows,
                    total_merged_rows=cached.total_merged_rows,
                    explanation=cached_exp,
                )

        t0 = time.perf_counter()
        try:
            if conn is not None:
                return self._route_with_conn(conn, req, use_cache=use_cache)
            with get_connection() as managed_conn:
                return self._route_with_conn(managed_conn, req, use_cache=use_cache)
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._safe_record(
                req,
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=0,
                selected_shards=(),
                success=False,
                error_type=type(exc).__name__,
            )
            raise
