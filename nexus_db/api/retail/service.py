"""Retail service layer reusing existing NexusService, QueryRouter, and PostgreSQL tables."""

from __future__ import annotations

import time
from decimal import Decimal

import psycopg
from psycopg import sql

from nexus_db.api.retail.roles import RetailRole
from nexus_db.api.retail.schemas import (
    AdminBranchDetail,
    AdminBranchInventoryResponse,
    AdminInventoryItem,
    AdminInventoryUpdateRequest,
    AdminInventoryUpdateResponse,
    AdminOrderListResponse,
    AdminOrderStatusUpdateRequest,
    AdminOrderStatusUpdateResponse,
    AdminOrderSummary,
    CartValidateRequest,
    CartValidateResponse,
    CartValidatedLine,
    CheckoutRequest,
    CheckoutResponse,
    CustomerOrderDetailResponse,
    CustomerOrderListResponse,
    CustomerOrderSummary,
    OrderConfirmationLine,
    RetailAdminOverviewResponse,
    RetailBranchSummary,
    RetailProductDetailResponse,
    RetailProductItem,
    RetailProductListResponse,
    RetailStatusResponse,
)
from nexus_db.api.schemas import RoutingExplanationSchema
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.database.connection import get_connection
from nexus_db.sharding import QueryRequest, UnknownBranchError
from nexus_db.sharding.metadata import load_active_placement_map


class RetailService:
    """Coordinates retail operations through the shared NEXUS DB engine."""

    def __init__(self, nexus: NexusService) -> None:
        self.nexus = nexus

    def get_status(self, role: RetailRole) -> RetailStatusResponse:
        health = self.nexus.get_health()
        branches_count: int | None = None
        products_count: int | None = None

        if health.postgres_ok:
            try:
                # Route a lightweight reference lookup so retail traffic is observable in WorkloadMonitor
                prod_res = self.nexus.router.execute(
                    QueryRequest(query_type="reference_products", limit=1),
                    use_cache=True,
                )
                _ = prod_res
                with get_connection() as conn:
                    b_row = conn.execute("SELECT COUNT(*) AS c FROM shard_1.branches").fetchone()
                    p_row = conn.execute("SELECT COUNT(*) AS c FROM shard_1.products").fetchone()
                    branches_count = int(b_row["c"]) if b_row else 0
                    products_count = int(p_row["c"]) if p_row else 0
            except Exception:  # noqa: BLE001
                branches_count = None
                products_count = None

        return RetailStatusResponse(
            module="nexus_retail",
            role=role,
            postgres_ok=health.postgres_ok,
            active_strategy=health.active_strategy,
            branches_count=branches_count,
            products_count=products_count,
            planned_capabilities=[
                "Customer branch-aware product catalog & stock visibility",
                "Transactional order placement with branch_id shard routing",
                "Customer order tracking & history",
                "Admin inventory restock & low-stock alerts",
                "Automatic table-level cache invalidation on writes",
            ],
        )

    def list_branches(self) -> list[RetailBranchSummary]:
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT branch_id, branch_code, name, city, region "
                "FROM shard_1.branches WHERE is_active = TRUE ORDER BY branch_id"
            ).fetchall()
        return [
            RetailBranchSummary(
                branch_id=int(r["branch_id"]),
                branch_code=str(r["branch_code"]),
                name=str(r["name"]),
                city=str(r["city"]),
                region=str(r["region"]),
            )
            for r in rows
        ]

    def get_admin_overview(self, role: RetailRole) -> RetailAdminOverviewResponse:
        status = self.get_status(role)
        cache_cfg = self.nexus.get_cache_config()

        total_orders = 0
        total_revenue = 0.0
        low_stock_items = 0

        if status.postgres_ok:
            # Route branch sales aggregation through QueryRouter + CacheManager
            sales_res = self.nexus.router.execute(
                QueryRequest(query_type="branch_sales_summary", limit=200),
                use_cache=True,
            )
            for row in sales_res.rows:
                total_orders += int(row.get("order_count") or 0)
                total_revenue += float(row.get("total_revenue") or 0.0)

            with get_connection() as conn:
                for shard_name in self.nexus.shard_cfg.shard_names:
                    s = sql.Identifier(shard_name)
                    row = conn.execute(
                        sql.SQL("SELECT COUNT(*) AS c FROM {s}.inventory WHERE quantity <= reorder_level").format(s=s)
                    ).fetchone()
                    low_stock_items += int(row["c"]) if row else 0

        workload = self.nexus.get_workload_summary()
        return RetailAdminOverviewResponse(
            role=role,
            active_strategy=status.active_strategy,
            total_branches=status.branches_count or 0,
            total_products=status.products_count or 0,
            total_orders=total_orders,
            total_revenue=round(total_revenue, 2),
            low_stock_items=low_stock_items,
            cache_policy=cache_cfg.policy,
            observed_queries=workload.total_queries,
        )

    @staticmethod
    def _stock_status(quantity: int | None, reorder_level: int | None) -> str | None:
        if quantity is None:
            return None
        if quantity <= 0:
            return "out_of_stock"
        if reorder_level is not None and quantity <= reorder_level:
            return "low_stock"
        return "in_stock"

    @staticmethod
    def _to_routing_schema(exp) -> RoutingExplanationSchema:
        return RoutingExplanationSchema(
            query_type=exp.query_type,
            intent=exp.intent,
            execution_mode=exp.execution_mode,
            routing_strategy=exp.routing_strategy,
            selected_shards=list(exp.selected_shards),
            shards_contacted=exp.shards_contacted,
            reason=exp.reason,
            duration_ms=exp.duration_ms,
            per_shard_durations_ms=exp.per_shard_durations_ms,
            cache_hit=exp.cache_hit,
        )

    def _product_count_and_categories(
        self,
        category: str | None,
        search: str | None,
    ) -> tuple[int, list[str]]:
        clauses: list[str] = []
        params: list[object] = []
        if category:
            clauses.append("category = %s")
            params.append(category)
        if search:
            clauses.append("(name ILIKE %s OR sku ILIKE %s)")
            like = f"%{search.strip()}%"
            params.extend([like, like])
        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        with get_connection() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS c FROM shard_1.products {where_sql}",
                params,
            ).fetchone()
            cat_rows = conn.execute(
                "SELECT DISTINCT category FROM shard_1.products ORDER BY category"
            ).fetchall()
        total = int(total_row["c"]) if total_row else 0
        categories = [str(r["category"]) for r in cat_rows]
        return total, categories

    def list_products(
        self,
        *,
        branch_id: int | None = None,
        search: str | None = None,
        category: str | None = None,
        sort_by: str = "product_id",
        sort_desc: bool = False,
        limit: int = 12,
        offset: int = 0,
    ) -> RetailProductListResponse:
        clean_search = search.strip() if search and search.strip() else None
        clean_category = category.strip() if category and category.strip() else None

        if branch_id is not None:
            req = QueryRequest(
                query_type="inventory_lookup",
                branch_id=branch_id,
                category=clean_category,
                search=clean_search,
                sort_by=sort_by,
                sort_desc=sort_desc,
                limit=limit,
                offset=offset,
            )
        else:
            effective_sort = "product_id" if sort_by == "quantity" else sort_by
            req = QueryRequest(
                query_type="reference_products",
                category=clean_category,
                search=clean_search,
                sort_by=effective_sort,
                sort_desc=sort_desc,
                limit=limit,
                offset=offset,
            )

        res = self.nexus.router.execute(req, use_cache=True)
        total, categories = self._product_count_and_categories(clean_category, clean_search)

        items: list[RetailProductItem] = []
        for row in res.rows:
            qty = int(row["quantity"]) if "quantity" in row and row["quantity"] is not None else None
            reorder = (
                int(row["reorder_level"])
                if "reorder_level" in row and row["reorder_level"] is not None
                else None
            )
            items.append(
                RetailProductItem(
                    product_id=int(row["product_id"]),
                    sku=str(row["sku"]),
                    name=str(row.get("product_name") or row.get("name")),
                    category=str(row["category"]),
                    unit_price=float(row["unit_price"]),
                    is_active=bool(row.get("is_active", True)),
                    description=None,
                    branch_id=branch_id,
                    quantity=qty,
                    reorder_level=reorder,
                    stock_status=self._stock_status(qty, reorder),  # type: ignore[arg-type]
                )
            )

        return RetailProductListResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            categories=categories,
            routing=self._to_routing_schema(res.explanation),
        )

    def get_product(self, product_id: int, branch_id: int | None = None) -> RetailProductDetailResponse:
        if branch_id is not None:
            req = QueryRequest(
                query_type="inventory_lookup",
                branch_id=branch_id,
                product_id=product_id,
                limit=1,
            )
        else:
            req = QueryRequest(
                query_type="reference_products",
                product_id=product_id,
                limit=1,
            )

        res = self.nexus.router.execute(req, use_cache=True)
        if not res.rows:
            raise FileNotFoundError(f"Product {product_id} not found.")

        row = res.rows[0]
        qty = int(row["quantity"]) if "quantity" in row and row["quantity"] is not None else None
        reorder = (
            int(row["reorder_level"])
            if "reorder_level" in row and row["reorder_level"] is not None
            else None
        )
        item = RetailProductItem(
            product_id=int(row["product_id"]),
            sku=str(row["sku"]),
            name=str(row.get("product_name") or row.get("name")),
            category=str(row["category"]),
            unit_price=float(row["unit_price"]),
            is_active=bool(row.get("is_active", True)),
            description=None,
            branch_id=branch_id,
            quantity=qty,
            reorder_level=reorder,
            stock_status=self._stock_status(qty, reorder),  # type: ignore[arg-type]
        )
        return RetailProductDetailResponse(
            product=item,
            routing=self._to_routing_schema(res.explanation),
        )

    @staticmethod
    def _merge_cart_lines(items) -> dict[int, int]:
        merged: dict[int, int] = {}
        for item in items:
            merged[item.product_id] = merged.get(item.product_id, 0) + item.quantity
        return merged

    def validate_cart(
        self,
        payload: CartValidateRequest,
        conn: psycopg.Connection | None = None,
    ) -> CartValidateResponse:
        t0 = time.perf_counter()
        merged = self._merge_cart_lines(payload.items)
        product_ids = sorted(merged.keys())
        target_shard = "unknown"

        def _check(c: psycopg.Connection) -> CartValidateResponse:
            nonlocal target_shard
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if payload.branch_id not in placement:
                raise UnknownBranchError(f"Unknown branch_id={payload.branch_id}.")
            shard_name = placement[payload.branch_id]
            target_shard = shard_name
            s = sql.Identifier(shard_name)

            rows = c.execute(
                sql.SQL(
                    """
                    SELECT p.product_id, p.sku, p.name, p.unit_price, p.is_active,
                           COALESCE(i.quantity, 0) AS available_qty
                    FROM {s}.products p
                    LEFT JOIN {s}.inventory i
                      ON i.branch_id = %s AND i.product_id = p.product_id
                    WHERE p.product_id = ANY(%s)
                    ORDER BY p.product_id
                    """
                ).format(s=s),
                (payload.branch_id, product_ids),
            ).fetchall()
            by_pid = {int(r["product_id"]): r for r in rows}

            lines: list[CartValidatedLine] = []
            subtotal = Decimal("0.00")
            all_valid = True

            for pid in product_ids:
                req_qty = merged[pid]
                row = by_pid.get(pid)
                if row is None:
                    all_valid = False
                    lines.append(
                        CartValidatedLine(
                            product_id=pid,
                            sku="UNKNOWN",
                            name=f"Product #{pid}",
                            unit_price=0.0,
                            requested_quantity=req_qty,
                            available_quantity=0,
                            line_subtotal=0.0,
                            in_stock=False,
                            issue="Product not found.",
                        )
                    )
                    continue

                avail = int(row["available_qty"])
                unit_price = Decimal(row["unit_price"])
                line_sub = (unit_price * req_qty).quantize(Decimal("0.01"))
                in_stock = bool(row["is_active"]) and avail >= req_qty
                issue = None
                if not row["is_active"]:
                    all_valid = False
                    issue = "Product is inactive."
                elif avail < req_qty:
                    all_valid = False
                    issue = f"Only {avail} available at branch #{payload.branch_id}."

                subtotal += line_sub
                lines.append(
                    CartValidatedLine(
                        product_id=pid,
                        sku=str(row["sku"]),
                        name=str(row["name"]),
                        unit_price=float(unit_price),
                        requested_quantity=req_qty,
                        available_quantity=avail,
                        line_subtotal=float(line_sub),
                        in_stock=in_stock,
                        issue=issue,
                    )
                )

            return CartValidateResponse(
                branch_id=payload.branch_id,
                valid=all_valid,
                items=lines,
                subtotal=float(subtotal),
                total=float(subtotal),
            )

        try:
            if conn is not None:
                res = _check(conn)
            else:
                with get_connection() as managed:
                    res = _check(managed)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record(
                QueryRequest(
                    query_type="inventory_lookup",
                    branch_id=payload.branch_id,
                    product_id=product_ids[0] if len(product_ids) == 1 else None,
                    limit=len(product_ids) or 1,
                ),
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=0,
                selected_shards=(),
                success=False,
                error_type=type(exc).__name__,
            )
            raise

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.nexus.monitor.record(
            QueryRequest(
                query_type="inventory_lookup",
                branch_id=payload.branch_id,
                product_id=product_ids[0] if len(product_ids) == 1 else None,
                limit=len(product_ids) or 1,
            ),
            duration_ms=elapsed_ms,
            cache_hit=False,
            shards_contacted=1,
            selected_shards=(target_shard,),
            per_shard_durations_ms={target_shard: elapsed_ms},
            success=True,
        )
        return res

    def checkout(
        self,
        payload: CheckoutRequest,
        conn: psycopg.Connection | None = None,
    ) -> CheckoutResponse:
        t0 = time.perf_counter()
        merged = self._merge_cart_lines(payload.items)
        product_ids = sorted(merged.keys())
        target_shard = "unknown"

        def _tx(c: psycopg.Connection) -> CheckoutResponse:
            nonlocal target_shard
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if payload.branch_id not in placement:
                raise UnknownBranchError(f"Unknown branch_id={payload.branch_id}.")
            target_shard = placement[payload.branch_id]
            s = sql.Identifier(target_shard)

            # Lock inventory rows in sorted product_id order to prevent overselling & deadlocks
            locked_rows = c.execute(
                sql.SQL(
                    """
                    SELECT p.product_id, p.sku, p.name, p.unit_price, p.is_active,
                           i.quantity AS available_qty
                    FROM {s}.products p
                    JOIN {s}.inventory i
                      ON i.branch_id = %s AND i.product_id = p.product_id
                    WHERE p.product_id = ANY(%s)
                    ORDER BY p.product_id
                    FOR UPDATE OF i
                    """
                ).format(s=s),
                (payload.branch_id, product_ids),
            ).fetchall()
            by_pid = {int(r["product_id"]): r for r in locked_rows}

            total_amount = Decimal("0.00")
            order_lines: list[tuple[int, int, str, str, int, Decimal, Decimal]] = []

            for line_no, pid in enumerate(product_ids, start=1):
                req_qty = merged[pid]
                row = by_pid.get(pid)
                if row is None or not row["is_active"]:
                    raise ValueError(f"Product {pid} is unavailable.")
                avail = row["available_qty"]
                if avail is None or int(avail) < req_qty:
                    avail_num = 0 if avail is None else int(avail)
                    raise ValueError(
                        f"Insufficient stock for {row['name']} (requested {req_qty}, available {avail_num})."
                    )

                unit_price = Decimal(row["unit_price"])
                line_sub = (unit_price * req_qty).quantize(Decimal("0.01"))
                total_amount += line_sub
                order_lines.append((line_no, pid, str(row["sku"]), str(row["name"]), req_qty, unit_price, line_sub))

            # Deduct inventory atomically
            for _, pid, _, _, req_qty, _, _ in order_lines:
                c.execute(
                    sql.SQL(
                        """
                        UPDATE {s}.inventory
                        SET quantity = quantity - %s, updated_at = NOW()
                        WHERE branch_id = %s AND product_id = %s AND quantity >= %s
                        """
                    ).format(s=s),
                    (req_qty, payload.branch_id, pid, req_qty),
                )

            order_status = "paid" if payload.payment_method == "demo_card" else "pending"
            ord_row = c.execute(
                sql.SQL(
                    """
                    INSERT INTO {s}.orders (branch_id, customer_name, customer_email, status, total_amount)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING order_id, order_date
                    """
                ).format(s=s),
                (
                    payload.branch_id,
                    payload.customer_name.strip(),
                    payload.customer_email.strip().lower(),
                    order_status,
                    total_amount,
                ),
            ).fetchone()
            order_id = int(ord_row["order_id"])
            order_date = ord_row["order_date"].isoformat()

            for line_no, pid, _, _, req_qty, unit_price, _ in order_lines:
                c.execute(
                    sql.SQL(
                        """
                        INSERT INTO {s}.order_items (branch_id, order_id, line_no, product_id, quantity, unit_price)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """
                    ).format(s=s),
                    (payload.branch_id, order_id, line_no, pid, req_qty, unit_price),
                )

            payment_label = (
                "Demo Card (No real payment processed)"
                if payload.payment_method == "demo_card"
                else "Cash on Delivery (Demo)"
            )
            return CheckoutResponse(
                order_id=order_id,
                branch_id=payload.branch_id,
                shard_name=target_shard,
                customer_name=payload.customer_name.strip(),
                customer_email=payload.customer_email.strip().lower(),
                status=order_status,
                payment_method_label=payment_label,
                total_amount=float(total_amount),
                order_date=order_date,
                items=[
                    OrderConfirmationLine(
                        line_no=ln,
                        product_id=pid,
                        sku=sku,
                        name=name,
                        quantity=qty,
                        unit_price=float(up),
                        line_subtotal=float(sub),
                    )
                    for ln, pid, sku, name, qty, up, sub in order_lines
                ],
                invalidated_cache_entries=0,
            )

        try:
            if conn is not None:
                confirmation = _tx(conn)
            else:
                with get_connection() as managed:
                    confirmation = _tx(managed)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record_write(
                "retail_checkout",
                duration_ms=elapsed_ms,
                selected_shards=(),
                branch_id=payload.branch_id,
                success=False,
                error_type=type(exc).__name__,
            )
            raise

        # Invalidate affected cache tables after successful commit
        removed = (
            self.nexus.cache.invalidate_table("inventory")
            + self.nexus.cache.invalidate_table("orders")
            + self.nexus.cache.invalidate_table("order_items")
        )
        confirmation.invalidated_cache_entries = removed

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.nexus.monitor.record_write(
            "retail_checkout",
            duration_ms=elapsed_ms,
            selected_shards=(target_shard,),
            branch_id=payload.branch_id,
            product_id=product_ids[0] if len(product_ids) == 1 else None,
            success=True,
        )
        return confirmation

    @staticmethod
    def _tracking_stage(db_status: str) -> str:
        if db_status in ("paid", "shipped"):
            return "processing"
        if db_status in ("pending", "delivered", "cancelled"):
            return db_status
        return "processing"

    @staticmethod
    def _status_filter_values(status_filter: str | None) -> list[str] | None:
        if not status_filter:
            return None
        if status_filter == "processing":
            return ["paid", "shipped"]
        return [status_filter]

    def list_customer_orders(
        self,
        customer_email: str,
        *,
        status: str | None = None,
        branch_id: int | None = None,
        limit: int = 10,
        offset: int = 0,
        conn: psycopg.Connection | None = None,
    ) -> CustomerOrderListResponse:
        t0 = time.perf_counter()
        clean_email = customer_email.strip().lower()
        statuses = self._status_filter_values(status)

        def _query(c: psycopg.Connection) -> CustomerOrderListResponse:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id is not None:
                if branch_id not in placement:
                    raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
                target_shards = (placement[branch_id],)
            else:
                target_shards = tuple(self.nexus.shard_cfg.shard_names)

            all_rows: list[CustomerOrderSummary] = []
            for shard_name in target_shards:
                s = sql.Identifier(shard_name)
                clauses = [sql.SQL("LOWER(o.customer_email) = %s")]
                params: list[object] = [clean_email]
                if branch_id is not None:
                    clauses.append(sql.SQL("o.branch_id = %s"))
                    params.append(branch_id)
                if statuses is not None:
                    clauses.append(sql.SQL("o.status = ANY(%s)"))
                    params.append(statuses)

                where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
                rows = c.execute(
                    sql.SQL(
                        """
                        SELECT o.order_id, o.branch_id, b.name AS branch_name,
                               o.status, o.order_date, o.total_amount
                        FROM {s}.orders o
                        JOIN {s}.branches b ON b.branch_id = o.branch_id
                        {where}
                        ORDER BY o.order_date DESC, o.order_id DESC
                        """
                    ).format(s=s, where=where_sql),
                    params,
                ).fetchall()

                for r in rows:
                    db_status = str(r["status"])
                    all_rows.append(
                        CustomerOrderSummary(
                            order_id=int(r["order_id"]),
                            branch_id=int(r["branch_id"]),
                            branch_name=str(r["branch_name"]),
                            shard_name=shard_name,
                            status=db_status,
                            tracking_stage=self._tracking_stage(db_status),  # type: ignore[arg-type]
                            order_date=r["order_date"].isoformat(),
                            total_amount=float(r["total_amount"]),
                        )
                    )

            all_rows.sort(key=lambda x: (x.order_date, x.order_id), reverse=True)
            total = len(all_rows)
            paged = all_rows[offset : offset + limit]

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record(
                QueryRequest(query_type="orders_search", branch_id=branch_id, limit=limit, offset=offset),
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=len(target_shards),
                selected_shards=target_shards,
                success=True,
            )
            return CustomerOrderListResponse(items=paged, total=total, limit=limit, offset=offset)

        if conn is not None:
            return _query(conn)
        with get_connection() as managed:
            return _query(managed)

    def list_admin_orders(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        branch_id: int | None = None,
        limit: int = 15,
        offset: int = 0,
        conn: psycopg.Connection | None = None,
    ) -> AdminOrderListResponse:
        t0 = time.perf_counter()
        statuses = self._status_filter_values(status)
        clean_search = search.strip() if search and search.strip() else None

        def _query(c: psycopg.Connection) -> AdminOrderListResponse:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id is not None:
                if branch_id not in placement:
                    raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
                target_shards = (placement[branch_id],)
            else:
                target_shards = tuple(self.nexus.shard_cfg.shard_names)

            per_shard_limit = offset + limit
            merged: list[AdminOrderSummary] = []
            total_count = 0

            for shard_name in target_shards:
                s = sql.Identifier(shard_name)
                clauses: list[sql.Composed] = []
                params: list[object] = []
                if branch_id is not None:
                    clauses.append(sql.SQL("o.branch_id = %s"))
                    params.append(branch_id)
                if statuses is not None:
                    clauses.append(sql.SQL("o.status = ANY(%s)"))
                    params.append(statuses)
                if clean_search:
                    like = f"%{clean_search}%"
                    clauses.append(
                        sql.SQL("(CAST(o.order_id AS TEXT) ILIKE %s OR o.customer_name ILIKE %s OR COALESCE(o.customer_email, '') ILIKE %s)")
                    )
                    params.extend([like, like, like])

                where_sql = (
                    sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses) if clauses else sql.SQL("")
                )
                cnt_row = c.execute(
                    sql.SQL("SELECT COUNT(*) AS c FROM {s}.orders o {where}").format(s=s, where=where_sql),
                    params,
                ).fetchone()
                total_count += int(cnt_row["c"]) if cnt_row else 0

                rows = c.execute(
                    sql.SQL(
                        """
                        SELECT o.order_id, o.branch_id, b.name AS branch_name,
                               o.customer_name, o.customer_email, o.status, o.order_date, o.total_amount
                        FROM {s}.orders o
                        JOIN {s}.branches b ON b.branch_id = o.branch_id
                        {where}
                        ORDER BY o.order_date DESC, o.order_id DESC
                        LIMIT %s
                        """
                    ).format(s=s, where=where_sql),
                    [*params, per_shard_limit],
                ).fetchall()

                for r in rows:
                    db_status = str(r["status"])
                    merged.append(
                        AdminOrderSummary(
                            order_id=int(r["order_id"]),
                            branch_id=int(r["branch_id"]),
                            branch_name=str(r["branch_name"]),
                            shard_name=shard_name,
                            customer_name=str(r["customer_name"]),
                            customer_email=str(r["customer_email"]) if r["customer_email"] else None,
                            status=db_status,
                            tracking_stage=self._tracking_stage(db_status),  # type: ignore[arg-type]
                            order_date=r["order_date"].isoformat(),
                            total_amount=float(r["total_amount"]),
                        )
                    )

            merged.sort(key=lambda x: (x.order_date, x.order_id), reverse=True)
            paged = merged[offset : offset + limit]

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record(
                QueryRequest(query_type="orders_search", branch_id=branch_id, limit=limit, offset=offset),
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=len(target_shards),
                selected_shards=target_shards,
                success=True,
            )
            return AdminOrderListResponse(items=paged, total=total_count, limit=limit, offset=offset)

        if conn is not None:
            return _query(conn)
        with get_connection() as managed:
            return _query(managed)

    def get_admin_order(
        self,
        order_id: int,
        *,
        branch_id: int | None = None,
        conn: psycopg.Connection | None = None,
    ) -> CustomerOrderDetailResponse:
        t0 = time.perf_counter()

        def _query(c: psycopg.Connection) -> CustomerOrderDetailResponse:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id is not None:
                if branch_id not in placement:
                    raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
                target_shards = (placement[branch_id],)
            else:
                target_shards = tuple(self.nexus.shard_cfg.shard_names)

            found_row = None
            found_shard = ""
            for shard_name in target_shards:
                s = sql.Identifier(shard_name)
                clauses = [sql.SQL("o.order_id = %s")]
                params: list[object] = [order_id]
                if branch_id is not None:
                    clauses.append(sql.SQL("o.branch_id = %s"))
                    params.append(branch_id)
                where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
                row = c.execute(
                    sql.SQL(
                        """
                        SELECT o.order_id, o.branch_id, b.name AS branch_name,
                               o.customer_name, o.customer_email, o.status, o.order_date, o.total_amount
                        FROM {s}.orders o
                        JOIN {s}.branches b ON b.branch_id = o.branch_id
                        {where}
                        LIMIT 1
                        """
                    ).format(s=s, where=where_sql),
                    params,
                ).fetchone()
                if row is not None:
                    found_row = row
                    found_shard = shard_name
                    break

            if found_row is None:
                raise FileNotFoundError(f"Order {order_id} not found.")

            s = sql.Identifier(found_shard)
            item_rows = c.execute(
                sql.SQL(
                    """
                    SELECT oi.line_no, oi.product_id, p.sku, p.name, oi.quantity, oi.unit_price
                    FROM {s}.order_items oi
                    JOIN {s}.products p ON p.product_id = oi.product_id
                    WHERE oi.branch_id = %s AND oi.order_id = %s
                    ORDER BY oi.line_no ASC
                    """
                ).format(s=s),
                (int(found_row["branch_id"]), order_id),
            ).fetchall()

            lines = [
                OrderConfirmationLine(
                    line_no=int(ir["line_no"]),
                    product_id=int(ir["product_id"]),
                    sku=str(ir["sku"]),
                    name=str(ir["name"]),
                    quantity=int(ir["quantity"]),
                    unit_price=float(ir["unit_price"]),
                    line_subtotal=float((Decimal(ir["unit_price"]) * int(ir["quantity"])).quantize(Decimal("0.01"))),
                )
                for ir in item_rows
            ]

            db_status = str(found_row["status"])
            summary = CustomerOrderSummary(
                order_id=int(found_row["order_id"]),
                branch_id=int(found_row["branch_id"]),
                branch_name=str(found_row["branch_name"]),
                shard_name=found_shard,
                status=db_status,
                tracking_stage=self._tracking_stage(db_status),  # type: ignore[arg-type]
                order_date=found_row["order_date"].isoformat(),
                total_amount=float(found_row["total_amount"]),
            )

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record(
                QueryRequest(query_type="orders_search", branch_id=summary.branch_id, limit=1),
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=1,
                selected_shards=(found_shard,),
                success=True,
            )
            return CustomerOrderDetailResponse(
                order=summary,
                customer_name=str(found_row["customer_name"]),
                customer_email=str(found_row["customer_email"] or ""),
                items=lines,
            )

        if conn is not None:
            return _query(conn)
        with get_connection() as managed:
            return _query(managed)

    def update_admin_order_status(
        self,
        order_id: int,
        payload: AdminOrderStatusUpdateRequest,
        conn: psycopg.Connection | None = None,
    ) -> AdminOrderStatusUpdateResponse:
        t0 = time.perf_counter()
        target_shard = "unknown"

        def _tx(c: psycopg.Connection) -> AdminOrderSummary:
            nonlocal target_shard
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if payload.branch_id not in placement:
                raise UnknownBranchError(f"Unknown branch_id={payload.branch_id}.")
            target_shard = placement[payload.branch_id]
            s = sql.Identifier(target_shard)

            updated = c.execute(
                sql.SQL(
                    """
                    UPDATE {s}.orders
                    SET status = %s
                    WHERE branch_id = %s AND order_id = %s
                    RETURNING order_id, branch_id, customer_name, customer_email, status, order_date, total_amount
                    """
                ).format(s=s),
                (payload.status, payload.branch_id, order_id),
            ).fetchone()
            if updated is None:
                raise FileNotFoundError(f"Order {order_id} at branch {payload.branch_id} not found.")

            b_row = c.execute(
                sql.SQL("SELECT name FROM {s}.branches WHERE branch_id = %s").format(s=s),
                (payload.branch_id,),
            ).fetchone()
            branch_name = str(b_row["name"]) if b_row else f"Branch #{payload.branch_id}"
            db_status = str(updated["status"])
            return AdminOrderSummary(
                order_id=int(updated["order_id"]),
                branch_id=int(updated["branch_id"]),
                branch_name=branch_name,
                shard_name=target_shard,
                customer_name=str(updated["customer_name"]),
                customer_email=str(updated["customer_email"]) if updated["customer_email"] else None,
                status=db_status,
                tracking_stage=self._tracking_stage(db_status),  # type: ignore[arg-type]
                order_date=updated["order_date"].isoformat(),
                total_amount=float(updated["total_amount"]),
            )

        try:
            if conn is not None:
                summary = _tx(conn)
            else:
                with get_connection() as managed:
                    summary = _tx(managed)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record_write(
                "admin_order_status_update",
                duration_ms=elapsed_ms,
                selected_shards=(),
                branch_id=payload.branch_id,
                success=False,
                error_type=type(exc).__name__,
            )
            raise

        removed = (
            self.nexus.cache.invalidate_table("orders")
            + self.nexus.cache.invalidate_table("order_items")
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.nexus.monitor.record_write(
            "admin_order_status_update",
            duration_ms=elapsed_ms,
            selected_shards=(target_shard,),
            branch_id=payload.branch_id,
            success=True,
        )
        return AdminOrderStatusUpdateResponse(order=summary, invalidated_cache_entries=removed)

    def list_admin_branches(self, conn: psycopg.Connection | None = None) -> list[AdminBranchDetail]:
        def _query(c: psycopg.Connection) -> list[AdminBranchDetail]:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            low_counts: dict[int, int] = {}
            for shard_name in self.nexus.shard_cfg.shard_names:
                s = sql.Identifier(shard_name)
                rows = c.execute(
                    sql.SQL(
                        "SELECT branch_id, COUNT(*) AS c FROM {s}.inventory "
                        "WHERE quantity <= reorder_level GROUP BY branch_id"
                    ).format(s=s)
                ).fetchall()
                for r in rows:
                    low_counts[int(r["branch_id"])] = int(r["c"])

            b_rows = c.execute(
                "SELECT branch_id, branch_code, name, city, region, opened_on, is_active "
                "FROM shard_1.branches ORDER BY branch_id ASC"
            ).fetchall()
            return [
                AdminBranchDetail(
                    branch_id=int(b["branch_id"]),
                    branch_code=str(b["branch_code"]),
                    name=str(b["name"]),
                    city=str(b["city"]),
                    region=str(b["region"]),
                    opened_on=b["opened_on"].isoformat(),
                    is_active=bool(b["is_active"]),
                    shard_name=placement.get(int(b["branch_id"]), "unknown"),
                    low_stock_count=low_counts.get(int(b["branch_id"]), 0),
                )
                for b in b_rows
            ]

        if conn is not None:
            return _query(conn)
        with get_connection() as managed:
            return _query(managed)

    def get_admin_branch_inventory(
        self,
        branch_id: int,
        *,
        search: str | None = None,
        category: str | None = None,
        low_stock_only: bool = False,
        sort_by: str = "product_id",
        sort_desc: bool = False,
        limit: int = 15,
        offset: int = 0,
        conn: psycopg.Connection | None = None,
    ) -> AdminBranchInventoryResponse:
        clean_search = search.strip() if search and search.strip() else None
        clean_category = category.strip() if category and category.strip() else None

        def _run(c: psycopg.Connection) -> AdminBranchInventoryResponse:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id not in placement:
                raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
            shard_name = placement[branch_id]
            s = sql.Identifier(shard_name)

            b_row = c.execute(
                sql.SQL(
                    "SELECT branch_id, branch_code, name, city, region, opened_on, is_active "
                    "FROM {s}.branches WHERE branch_id = %s"
                ).format(s=s),
                (branch_id,),
            ).fetchone()
            if b_row is None:
                raise FileNotFoundError(f"Branch {branch_id} not found.")

            low_row = c.execute(
                sql.SQL(
                    "SELECT COUNT(*) AS c FROM {s}.inventory WHERE branch_id = %s AND quantity <= reorder_level"
                ).format(s=s),
                (branch_id,),
            ).fetchone()
            low_count = int(low_row["c"]) if low_row else 0

            # Route inventory read through QueryRouter + CacheManager
            req = QueryRequest(
                query_type="inventory_lookup",
                branch_id=branch_id,
                category=clean_category,
                search=clean_search,
                low_stock_only=low_stock_only,
                sort_by=sort_by,
                sort_desc=sort_desc,
                limit=limit,
                offset=offset,
            )
            res = self.nexus.router.execute(req, conn=c, use_cache=True)

            # Total matching count + categories for pagination
            clauses = [sql.SQL("i.branch_id = %s")]
            params: list[object] = [branch_id]
            if clean_category:
                clauses.append(sql.SQL("p.category = %s"))
                params.append(clean_category)
            if clean_search:
                like = f"%{clean_search}%"
                clauses.append(sql.SQL("(p.name ILIKE %s OR p.sku ILIKE %s)"))
                params.extend([like, like])
            if low_stock_only:
                clauses.append(sql.SQL("i.quantity <= i.reorder_level"))

            where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)
            tot_row = c.execute(
                sql.SQL(
                    "SELECT COUNT(*) AS c FROM {s}.inventory i JOIN {s}.products p ON p.product_id = i.product_id {where}"
                ).format(s=s, where=where_sql),
                params,
            ).fetchone()
            total = int(tot_row["c"]) if tot_row else 0

            cat_rows = c.execute(
                sql.SQL("SELECT DISTINCT category FROM {s}.products ORDER BY category").format(s=s)
            ).fetchall()
            categories = [str(r["category"]) for r in cat_rows]

            items = [
                AdminInventoryItem(
                    branch_id=int(r["branch_id"]),
                    product_id=int(r["product_id"]),
                    sku=str(r["sku"]),
                    name=str(r["product_name"]),
                    category=str(r["category"]),
                    unit_price=float(r["unit_price"]),
                    quantity=int(r["quantity"]),
                    reorder_level=int(r["reorder_level"]),
                    stock_status=self._stock_status(int(r["quantity"]), int(r["reorder_level"])),  # type: ignore[arg-type]
                    updated_at=r["updated_at"].isoformat(),
                )
                for r in res.rows
            ]

            branch_detail = AdminBranchDetail(
                branch_id=int(b_row["branch_id"]),
                branch_code=str(b_row["branch_code"]),
                name=str(b_row["name"]),
                city=str(b_row["city"]),
                region=str(b_row["region"]),
                opened_on=b_row["opened_on"].isoformat(),
                is_active=bool(b_row["is_active"]),
                shard_name=shard_name,
                low_stock_count=low_count,
            )
            return AdminBranchInventoryResponse(
                branch=branch_detail,
                items=items,
                total=total,
                limit=limit,
                offset=offset,
                categories=categories,
                routing=self._to_routing_schema(res.explanation),
            )

        if conn is not None:
            return _run(conn)
        with get_connection() as managed:
            return _run(managed)

    def update_admin_inventory(
        self,
        branch_id: int,
        product_id: int,
        payload: AdminInventoryUpdateRequest,
        conn: psycopg.Connection | None = None,
    ) -> AdminInventoryUpdateResponse:
        if payload.quantity < 0:
            raise ValueError("Inventory quantity cannot be negative.")
        t0 = time.perf_counter()
        target_shard = "unknown"

        def _tx(c: psycopg.Connection) -> AdminInventoryItem:
            nonlocal target_shard
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id not in placement:
                raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
            target_shard = placement[branch_id]
            s = sql.Identifier(target_shard)

            updated = c.execute(
                sql.SQL(
                    """
                    UPDATE {s}.inventory
                    SET quantity = %s,
                        reorder_level = COALESCE(%s, reorder_level),
                        updated_at = NOW()
                    WHERE branch_id = %s AND product_id = %s
                    RETURNING branch_id, product_id, quantity, reorder_level, updated_at
                    """
                ).format(s=s),
                (payload.quantity, payload.reorder_level, branch_id, product_id),
            ).fetchone()
            if updated is None:
                raise FileNotFoundError(f"Inventory record for branch {branch_id}, product {product_id} not found.")

            p_row = c.execute(
                sql.SQL("SELECT sku, name, category, unit_price FROM {s}.products WHERE product_id = %s").format(s=s),
                (product_id,),
            ).fetchone()
            qty = int(updated["quantity"])
            reorder = int(updated["reorder_level"])
            return AdminInventoryItem(
                branch_id=int(updated["branch_id"]),
                product_id=int(updated["product_id"]),
                sku=str(p_row["sku"]),
                name=str(p_row["name"]),
                category=str(p_row["category"]),
                unit_price=float(p_row["unit_price"]),
                quantity=qty,
                reorder_level=reorder,
                stock_status=self._stock_status(qty, reorder),  # type: ignore[arg-type]
                updated_at=updated["updated_at"].isoformat(),
            )

        try:
            if conn is not None:
                item = _tx(conn)
            else:
                with get_connection() as managed:
                    item = _tx(managed)
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record_write(
                "admin_inventory_update",
                duration_ms=elapsed_ms,
                selected_shards=(),
                branch_id=branch_id,
                success=False,
                error_type=type(exc).__name__,
            )
            raise

        removed = (
            self.nexus.cache.invalidate_table("inventory")
            + self.nexus.cache.invalidate_table("products")
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.nexus.monitor.record_write(
            "admin_inventory_update",
            duration_ms=elapsed_ms,
            selected_shards=(target_shard,),
            branch_id=branch_id,
            product_id=product_id,
            success=True,
        )
        return AdminInventoryUpdateResponse(item=item, shard_name=target_shard, invalidated_cache_entries=removed)

    def get_customer_order(
        self,
        customer_email: str,
        order_id: int,
        *,
        branch_id: int | None = None,
        conn: psycopg.Connection | None = None,
    ) -> CustomerOrderDetailResponse:
        t0 = time.perf_counter()
        clean_email = customer_email.strip().lower()

        def _query(c: psycopg.Connection) -> CustomerOrderDetailResponse:
            _, placement = load_active_placement_map(c, self.nexus.shard_cfg)
            if branch_id is not None:
                if branch_id not in placement:
                    raise UnknownBranchError(f"Unknown branch_id={branch_id}.")
                target_shards = (placement[branch_id],)
            else:
                target_shards = tuple(self.nexus.shard_cfg.shard_names)

            found_row = None
            found_shard = ""
            for shard_name in target_shards:
                s = sql.Identifier(shard_name)
                clauses = [sql.SQL("o.order_id = %s")]
                params: list[object] = [order_id]
                if branch_id is not None:
                    clauses.append(sql.SQL("o.branch_id = %s"))
                    params.append(branch_id)
                where_sql = sql.SQL("WHERE ") + sql.SQL(" AND ").join(clauses)

                row = c.execute(
                    sql.SQL(
                        """
                        SELECT o.order_id, o.branch_id, b.name AS branch_name,
                               o.customer_name, o.customer_email, o.status, o.order_date, o.total_amount
                        FROM {s}.orders o
                        JOIN {s}.branches b ON b.branch_id = o.branch_id
                        {where}
                        LIMIT 1
                        """
                    ).format(s=s, where=where_sql),
                    params,
                ).fetchone()
                if row is not None:
                    found_row = row
                    found_shard = shard_name
                    break

            if found_row is None:
                raise FileNotFoundError(f"Order {order_id} not found.")

            owner_email = str(found_row["customer_email"] or "").strip().lower()
            if owner_email != clean_email:
                raise PermissionError("You do not have permission to view this order.")

            s = sql.Identifier(found_shard)
            item_rows = c.execute(
                sql.SQL(
                    """
                    SELECT oi.line_no, oi.product_id, p.sku, p.name, oi.quantity, oi.unit_price
                    FROM {s}.order_items oi
                    JOIN {s}.products p ON p.product_id = oi.product_id
                    WHERE oi.branch_id = %s AND oi.order_id = %s
                    ORDER BY oi.line_no ASC
                    """
                ).format(s=s),
                (int(found_row["branch_id"]), order_id),
            ).fetchall()

            lines = [
                OrderConfirmationLine(
                    line_no=int(ir["line_no"]),
                    product_id=int(ir["product_id"]),
                    sku=str(ir["sku"]),
                    name=str(ir["name"]),
                    quantity=int(ir["quantity"]),
                    unit_price=float(ir["unit_price"]),
                    line_subtotal=float((Decimal(ir["unit_price"]) * int(ir["quantity"])).quantize(Decimal("0.01"))),
                )
                for ir in item_rows
            ]

            db_status = str(found_row["status"])
            summary = CustomerOrderSummary(
                order_id=int(found_row["order_id"]),
                branch_id=int(found_row["branch_id"]),
                branch_name=str(found_row["branch_name"]),
                shard_name=found_shard,
                status=db_status,
                tracking_stage=self._tracking_stage(db_status),  # type: ignore[arg-type]
                order_date=found_row["order_date"].isoformat(),
                total_amount=float(found_row["total_amount"]),
            )

            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.nexus.monitor.record(
                QueryRequest(query_type="orders_search", branch_id=summary.branch_id, limit=1),
                duration_ms=elapsed_ms,
                cache_hit=False,
                shards_contacted=1,
                selected_shards=(found_shard,),
                success=True,
            )

            return CustomerOrderDetailResponse(
                order=summary,
                customer_name=str(found_row["customer_name"]),
                customer_email=str(found_row["customer_email"]),
                items=lines,
            )

        if conn is not None:
            return _query(conn)
        with get_connection() as managed:
            return _query(managed)
