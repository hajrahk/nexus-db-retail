"""Retail authentication and role-protected API routes mounted under /api/retail."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.retail.roles import (
    AuthUser,
    get_current_user,
    get_optional_user,
    require_admin_user,
)
from nexus_db.api.retail.schemas import (
    AdminBranchDetail,
    AdminBranchInventoryResponse,
    AdminInventoryUpdateRequest,
    AdminInventoryUpdateResponse,
    AdminOrderListResponse,
    AdminOrderStatusUpdateRequest,
    AdminOrderStatusUpdateResponse,
    CartValidateRequest,
    CartValidateResponse,
    CheckoutRequest,
    CheckoutResponse,
    CustomerOrderDetailResponse,
    CustomerOrderListResponse,
    OrderFilterStatus,
    RetailAdminOverviewResponse,
    RetailAuthResponse,
    RetailBranchSummary,
    RetailLoginRequest,
    RetailProductDetailResponse,
    RetailProductListResponse,
    RetailRegisterRequest,
    RetailStatusResponse,
    RetailUserResponse,
)
from nexus_db.api.retail.service import RetailService
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api/retail", tags=["retail"])
_bearer = HTTPBearer(auto_error=False)


def _retail_service(svc: NexusService = Depends(get_nexus_service)) -> RetailService:
    return RetailService(svc)


def _to_user_resp(u: AuthUser) -> RetailUserResponse:
    return RetailUserResponse(user_id=u.user_id, email=u.email, full_name=u.full_name, role=u.role)


@router.post("/auth/register", response_model=RetailAuthResponse, status_code=201)
def register(
    payload: RetailRegisterRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> RetailAuthResponse:
    try:
        user, token, exp = svc.retail_auth.register(
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            role=payload.role,
            admin_code=payload.admin_code,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return RetailAuthResponse(access_token=token, expires_at=exp, user=_to_user_resp(user))


@router.post("/auth/login", response_model=RetailAuthResponse)
def login(
    payload: RetailLoginRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> RetailAuthResponse:
    try:
        user, token, exp = svc.retail_auth.login(email=payload.email, password=payload.password)
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return RetailAuthResponse(access_token=token, expires_at=exp, user=_to_user_resp(user))


@router.post("/auth/logout")
def logout(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    _user: AuthUser = Depends(get_current_user),
    svc: NexusService = Depends(get_nexus_service),
) -> dict[str, str]:
    if creds is not None:
        svc.retail_auth.logout(creds.credentials)
    return {"status": "logged_out"}


@router.get("/auth/me", response_model=RetailUserResponse)
def me(user: AuthUser = Depends(get_current_user)) -> RetailUserResponse:
    return _to_user_resp(user)


@router.get("/status", response_model=RetailStatusResponse)
def retail_status(
    user: AuthUser | None = Depends(get_optional_user),
    retail: RetailService = Depends(_retail_service),
) -> RetailStatusResponse:
    res = retail.get_status(user.role if user else "customer")
    res.authenticated = user is not None
    return res


@router.get("/branches", response_model=list[RetailBranchSummary])
def retail_branches(
    retail: RetailService = Depends(_retail_service),
) -> list[RetailBranchSummary]:
    return retail.list_branches()


@router.get("/shop/overview", response_model=RetailStatusResponse)
def retail_shop_overview(
    user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> RetailStatusResponse:
    res = retail.get_status(user.role)
    res.authenticated = True
    return res


@router.get("/admin/overview", response_model=RetailAdminOverviewResponse)
def retail_admin_overview(
    user: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> RetailAdminOverviewResponse:
    return retail.get_admin_overview(user.role)


@router.get("/products", response_model=RetailProductListResponse)
def list_retail_products(
    branch_id: int | None = Query(default=None, ge=1),
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
    sort_by: Literal["product_id", "name", "unit_price", "quantity"] = "product_id",
    sort_desc: bool = False,
    limit: int = Query(default=12, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> RetailProductListResponse:
    return retail.list_products(
        branch_id=branch_id,
        search=search,
        category=category,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
        offset=offset,
    )


@router.get("/products/{product_id}", response_model=RetailProductDetailResponse)
def get_retail_product(
    product_id: int,
    branch_id: int | None = Query(default=None, ge=1),
    _user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> RetailProductDetailResponse:
    if product_id < 1:
        raise HTTPException(status_code=400, detail="product_id must be >= 1.")
    return retail.get_product(product_id=product_id, branch_id=branch_id)


@router.post("/cart/validate", response_model=CartValidateResponse)
def validate_retail_cart(
    payload: CartValidateRequest,
    _user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> CartValidateResponse:
    return retail.validate_cart(payload)


@router.post("/checkout", response_model=CheckoutResponse, status_code=201)
def checkout_retail_order(
    payload: CheckoutRequest,
    _user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> CheckoutResponse:
    return retail.checkout(payload)


@router.get("/orders", response_model=CustomerOrderListResponse)
def list_customer_orders(
    status: OrderFilterStatus | None = None,
    branch_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> CustomerOrderListResponse:
    return retail.list_customer_orders(
        user.email,
        status=status,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )


@router.get("/orders/{order_id}", response_model=CustomerOrderDetailResponse)
def get_customer_order(
    order_id: int,
    branch_id: int | None = Query(default=None, ge=1),
    user: AuthUser = Depends(get_current_user),
    retail: RetailService = Depends(_retail_service),
) -> CustomerOrderDetailResponse:
    if order_id < 1:
        raise HTTPException(status_code=400, detail="order_id must be >= 1.")
    try:
        return retail.get_customer_order(user.email, order_id, branch_id=branch_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/admin/orders", response_model=AdminOrderListResponse)
def list_admin_orders(
    search: str | None = Query(default=None, max_length=120),
    status: OrderFilterStatus | None = None,
    branch_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=15, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> AdminOrderListResponse:
    return retail.list_admin_orders(
        search=search,
        status=status,
        branch_id=branch_id,
        limit=limit,
        offset=offset,
    )


@router.get("/admin/orders/{order_id}", response_model=CustomerOrderDetailResponse)
def get_admin_order(
    order_id: int,
    branch_id: int | None = Query(default=None, ge=1),
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> CustomerOrderDetailResponse:
    if order_id < 1:
        raise HTTPException(status_code=400, detail="order_id must be >= 1.")
    return retail.get_admin_order(order_id, branch_id=branch_id)


@router.patch("/admin/orders/{order_id}/status", response_model=AdminOrderStatusUpdateResponse)
def update_admin_order_status(
    order_id: int,
    payload: AdminOrderStatusUpdateRequest,
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> AdminOrderStatusUpdateResponse:
    if order_id < 1:
        raise HTTPException(status_code=400, detail="order_id must be >= 1.")
    return retail.update_admin_order_status(order_id, payload)


@router.get("/admin/branches", response_model=list[AdminBranchDetail])
def list_admin_branches(
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> list[AdminBranchDetail]:
    return retail.list_admin_branches()


@router.get("/admin/branches/{branch_id}/inventory", response_model=AdminBranchInventoryResponse)
def get_admin_branch_inventory(
    branch_id: int,
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
    low_stock_only: bool = False,
    sort_by: Literal["product_id", "name", "unit_price", "quantity"] = "product_id",
    sort_desc: bool = False,
    limit: int = Query(default=15, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> AdminBranchInventoryResponse:
    if branch_id < 1:
        raise HTTPException(status_code=400, detail="branch_id must be >= 1.")
    return retail.get_admin_branch_inventory(
        branch_id,
        search=search,
        category=category,
        low_stock_only=low_stock_only,
        sort_by=sort_by,
        sort_desc=sort_desc,
        limit=limit,
        offset=offset,
    )


@router.patch("/admin/branches/{branch_id}/inventory/{product_id}", response_model=AdminInventoryUpdateResponse)
def update_admin_inventory(
    branch_id: int,
    product_id: int,
    payload: AdminInventoryUpdateRequest,
    _admin: AuthUser = Depends(require_admin_user),
    retail: RetailService = Depends(_retail_service),
) -> AdminInventoryUpdateResponse:
    if branch_id < 1 or product_id < 1:
        raise HTTPException(status_code=400, detail="branch_id and product_id must be >= 1.")
    return retail.update_admin_inventory(branch_id, product_id, payload)
