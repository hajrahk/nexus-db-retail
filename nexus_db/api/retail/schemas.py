"""Pydantic schemas for NEXUS Retail authentication and endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from nexus_db.api.retail.auth import RetailRole
from nexus_db.api.schemas import RoutingExplanationSchema


class RetailRegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)
    role: RetailRole = "customer"
    admin_code: str = ""


class RetailLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class RetailUserResponse(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: RetailRole


class RetailAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: int
    user: RetailUserResponse


class RetailStatusResponse(BaseModel):
    module: str
    role: RetailRole
    authenticated: bool = False
    postgres_ok: bool
    active_strategy: str | None
    branches_count: int | None
    products_count: int | None
    planned_capabilities: list[str]


class RetailBranchSummary(BaseModel):
    branch_id: int
    branch_code: str
    name: str
    city: str
    region: str


class RetailAdminOverviewResponse(BaseModel):
    role: RetailRole
    active_strategy: str | None
    total_branches: int
    total_products: int
    total_orders: int = 0
    total_revenue: float = 0.0
    low_stock_items: int = 0
    cache_policy: str
    observed_queries: int


class RetailProductItem(BaseModel):
    product_id: int
    sku: str
    name: str
    category: str
    unit_price: float
    is_active: bool
    description: str | None = None
    branch_id: int | None = None
    quantity: int | None = None
    reorder_level: int | None = None
    stock_status: Literal["in_stock", "low_stock", "out_of_stock"] | None = None


class RetailProductListResponse(BaseModel):
    items: list[RetailProductItem]
    total: int
    limit: int
    offset: int
    categories: list[str]
    routing: RoutingExplanationSchema


class RetailProductDetailResponse(BaseModel):
    product: RetailProductItem
    routing: RoutingExplanationSchema


class CartLineInput(BaseModel):
    product_id: int = Field(ge=1)
    quantity: int = Field(ge=1, le=500)


class CartValidateRequest(BaseModel):
    branch_id: int = Field(ge=1)
    items: list[CartLineInput] = Field(min_length=1, max_length=100)


class CartValidatedLine(BaseModel):
    product_id: int
    sku: str
    name: str
    unit_price: float
    requested_quantity: int
    available_quantity: int
    line_subtotal: float
    in_stock: bool
    issue: str | None = None


class CartValidateResponse(BaseModel):
    branch_id: int
    valid: bool
    items: list[CartValidatedLine]
    subtotal: float
    total: float


class CheckoutRequest(BaseModel):
    branch_id: int = Field(ge=1)
    customer_name: str = Field(min_length=2, max_length=120)
    customer_email: str = Field(min_length=5, max_length=160, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    payment_method: Literal["demo_card", "demo_cod"] = "demo_card"
    items: list[CartLineInput] = Field(min_length=1, max_length=100)


class OrderConfirmationLine(BaseModel):
    line_no: int
    product_id: int
    sku: str
    name: str
    quantity: int
    unit_price: float
    line_subtotal: float


class CheckoutResponse(BaseModel):
    order_id: int
    branch_id: int
    shard_name: str
    customer_name: str
    customer_email: str
    status: str
    payment_method_label: str
    total_amount: float
    order_date: str
    items: list[OrderConfirmationLine]
    invalidated_cache_entries: int


TrackingStage = Literal["pending", "processing", "delivered", "cancelled"]
OrderFilterStatus = Literal["pending", "processing", "paid", "shipped", "delivered", "cancelled"]


class CustomerOrderSummary(BaseModel):
    order_id: int
    branch_id: int
    branch_name: str
    shard_name: str
    status: str
    tracking_stage: TrackingStage
    order_date: str
    total_amount: float


class CustomerOrderListResponse(BaseModel):
    items: list[CustomerOrderSummary]
    total: int
    limit: int
    offset: int


class CustomerOrderDetailResponse(BaseModel):
    order: CustomerOrderSummary
    customer_name: str
    customer_email: str
    items: list[OrderConfirmationLine]


ValidDbOrderStatus = Literal["pending", "paid", "shipped", "delivered", "cancelled"]


class AdminOrderSummary(BaseModel):
    order_id: int
    branch_id: int
    branch_name: str
    shard_name: str
    customer_name: str
    customer_email: str | None
    status: str
    tracking_stage: TrackingStage
    order_date: str
    total_amount: float


class AdminOrderListResponse(BaseModel):
    items: list[AdminOrderSummary]
    total: int
    limit: int
    offset: int


class AdminOrderStatusUpdateRequest(BaseModel):
    branch_id: int = Field(ge=1)
    status: ValidDbOrderStatus


class AdminOrderStatusUpdateResponse(BaseModel):
    order: AdminOrderSummary
    invalidated_cache_entries: int


class AdminBranchDetail(BaseModel):
    branch_id: int
    branch_code: str
    name: str
    city: str
    region: str
    opened_on: str
    is_active: bool
    shard_name: str
    low_stock_count: int


class AdminInventoryItem(BaseModel):
    branch_id: int
    product_id: int
    sku: str
    name: str
    category: str
    unit_price: float
    quantity: int
    reorder_level: int
    stock_status: Literal["in_stock", "low_stock", "out_of_stock"]
    updated_at: str


class AdminBranchInventoryResponse(BaseModel):
    branch: AdminBranchDetail
    items: list[AdminInventoryItem]
    total: int
    limit: int
    offset: int
    categories: list[str]
    routing: RoutingExplanationSchema


class AdminInventoryUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=1_000_000)
    reorder_level: int | None = Field(default=None, ge=0, le=100_000)


class AdminInventoryUpdateResponse(BaseModel):
    item: AdminInventoryItem
    shard_name: str
    invalidated_cache_entries: int
