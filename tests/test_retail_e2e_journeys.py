"""End-to-end customer and administrator journey tests for NEXUS Retail."""

from __future__ import annotations

from unittest.mock import MagicMock
import uuid

from fastapi.testclient import TestClient
import psycopg
import pytest

from nexus_db import config
from nexus_db.api.main import create_app
from nexus_db.api.retail.schemas import (
    AdminInventoryUpdateRequest,
    AdminOrderStatusUpdateRequest,
    CartLineInput,
    CartValidateRequest,
    CheckoutRequest,
)
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.data_generation import GenerationConfig, populate_database
from nexus_db.database.connection import check_connection, get_connection
from nexus_db.optimizer.telemetry import MongoTelemetryStore
from nexus_db.sharding import ShardConfig, distribute_shards, get_strategy
from nexus_db.sharding.schema import create_shard_schema

DB_OK, DB_MSG = check_connection()
requires_db = pytest.mark.skipif(not DB_OK, reason=f"PostgreSQL unavailable: {DB_MSG}")

E2E_SHARDS = ("e2e_s1", "e2e_s2", "e2e_s3", "e2e_s4")
E2E_CFG = ShardConfig(shard_names=E2E_SHARDS, source_schema="e2e_src", meta_schema="e2e_meta")


@requires_db
def test_customer_auth_catalog_cart_and_logout_http_e2e(tmp_path):
    """Customer registration, login, catalog search, product view, cart validation, orders, and logout."""
    mock_tel = MagicMock(spec=MongoTelemetryStore)
    mock_tel.is_available.return_value = True
    mock_tel.record_event.return_value = True
    svc = NexusService(benchmark_dir=tmp_path, telemetry=mock_tel)
    client = TestClient(create_app(service=svc))

    unique_email = f"e2e_cust_{uuid.uuid4().hex[:10]}@nexus.local"
    try:
        # 1. Register customer
        reg = client.post(
            "/api/retail/auth/register",
            json={
                "email": unique_email,
                "full_name": "E2E Customer",
                "password": "StrongPassword123!",
                "role": "customer",
            },
        )
        assert reg.status_code == 201
        reg_body = reg.json()
        assert reg_body["user"]["role"] == "customer"
        assert reg_body["access_token"]

        # 2. Login
        login = client.post(
            "/api/retail/auth/login",
            json={"email": unique_email, "password": "StrongPassword123!"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Customer cannot access admin routes
        assert client.get("/api/retail/admin/overview", headers=headers).status_code == 403
        assert client.get("/api/retail/admin/branches", headers=headers).status_code == 403

        # 4. Catalog search & branch stock visibility
        cat = client.get("/api/retail/products?branch_id=1&limit=5", headers=headers)
        assert cat.status_code == 200
        items = cat.json()["items"]
        assert len(items) >= 1
        pid = items[0]["product_id"]

        # 5. Product detail
        detail = client.get(f"/api/retail/products/{pid}?branch_id=1", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["product"]["product_id"] == pid

        # 6. Cart validation
        val = client.post(
            "/api/retail/cart/validate",
            headers=headers,
            json={"branch_id": 1, "items": [{"product_id": pid, "quantity": 1}]},
        )
        assert val.status_code == 200
        assert val.json()["items"][0]["product_id"] == pid

        # 7. Customer order history (empty for new user)
        orders = client.get("/api/retail/orders", headers=headers)
        assert orders.status_code == 200
        assert orders.json()["items"] == []

        # 8. Logout & token revocation
        out = client.post("/api/retail/auth/logout", headers=headers)
        assert out.status_code == 200
        assert client.get("/api/retail/auth/me", headers=headers).status_code == 401
    finally:
        with get_connection() as conn:
            conn.execute("DELETE FROM nexus_meta.retail_users WHERE email = %s", (unique_email,))
            conn.commit()


@requires_db
def test_customer_checkout_and_admin_fulfillment_inventory_sync(tmp_path):
    """Full lifecycle: checkout -> customer order view -> admin status update -> inventory restock."""
    conn = psycopg.connect(**config.postgres.connect_kwargs(), row_factory=psycopg.rows.dict_row)
    try:
        create_shard_schema(conn, E2E_CFG.source_schema)
        conn.execute(f"SET LOCAL search_path TO {E2E_CFG.source_schema}")
        populate_database(
            GenerationConfig(branches=4, products=6, orders=4, batch_size=4, seed=99, truncate=True),
            conn=conn,
        )
        conn.execute("SET LOCAL search_path TO public")
        distribute_shards(get_strategy("hash", shard_names=E2E_SHARDS), cfg=E2E_CFG, replace=True, conn=conn)

        mock_tel = MagicMock(spec=MongoTelemetryStore)
        mock_tel.is_available.return_value = True
        mock_tel.record_event.return_value = True
        svc = NexusService(shard_cfg=E2E_CFG, benchmark_dir=tmp_path, telemetry=mock_tel)
        retail = RetailService(svc)

        # 1. Cart validation at branch 1
        cart_res = retail.validate_cart(
            CartValidateRequest(branch_id=1, items=[CartLineInput(product_id=1, quantity=1)]),
            conn=conn,
        )
        assert cart_res.valid is True
        initial_avail = cart_res.items[0].available_quantity

        # 2. Customer checkout
        chk = retail.checkout(
            CheckoutRequest(
                branch_id=1,
                customer_name="Journey User",
                customer_email="journey@nexus.local",
                payment_method="demo_card",
                items=[CartLineInput(product_id=1, quantity=1)],
            ),
            conn=conn,
        )
        assert chk.order_id >= 1

        # 3. Customer views own order history & detail
        hist = retail.list_customer_orders("journey@nexus.local", conn=conn)
        assert len(hist.items) == 1
        assert hist.items[0].order_id == chk.order_id

        order_detail = retail.get_customer_order("journey@nexus.local", chk.order_id, branch_id=1, conn=conn)
        assert order_detail.order.order_id == chk.order_id
        assert len(order_detail.items) == 1

        # 4. Admin updates order status
        upd = retail.update_admin_order_status(
            chk.order_id,
            AdminOrderStatusUpdateRequest(branch_id=1, status="delivered"),
            conn=conn,
        )
        assert upd.order.status == "delivered"

        # 5. Admin restocks inventory and storefront validation reflects new quantity
        target_qty = initial_avail + 10
        restock = retail.update_admin_inventory(
            1,
            1,
            AdminInventoryUpdateRequest(quantity=target_qty, reorder_level=5),
            conn=conn,
        )
        assert restock.item.quantity == target_qty

        after_cart = retail.validate_cart(
            CartValidateRequest(branch_id=1, items=[CartLineInput(product_id=1, quantity=1)]),
            conn=conn,
        )
        assert after_cart.items[0].available_quantity == target_qty
    finally:
        conn.rollback()
        conn.close()
