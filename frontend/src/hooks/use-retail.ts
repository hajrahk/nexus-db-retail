"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchApi } from "@/lib/api";
import { useRetailRole } from "@/components/retail/role-context";
import type {
  AdminBranchDetail,
  AdminBranchInventoryResponse,
  AdminInventoryUpdateResponse,
  AdminOrderListResponse,
  AdminOrderStatusUpdateResponse,
  CartValidateResponse,
  CheckoutResponse,
  CustomerOrderDetailResponse,
  CustomerOrderListResponse,
  RetailAdminOverviewResponse,
  RetailBranchSummary,
  RetailProductDetailResponse,
  RetailProductListResponse,
  RetailStatusResponse,
  ValidDbOrderStatus,
} from "@/types/retail";

export function useRetailStatus() {
  const { token, isAuthenticated } = useRetailRole();
  return useQuery({
    queryKey: ["retail", "status", isAuthenticated],
    queryFn: () =>
      fetchApi<RetailStatusResponse>("/api/retail/status", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
  });
}

export function useRetailBranches() {
  return useQuery({
    queryKey: ["retail", "branches"],
    queryFn: () => fetchApi<RetailBranchSummary[]>("/api/retail/branches"),
  });
}

export function useRetailAdminOverview() {
  const { token, user } = useRetailRole();
  return useQuery({
    queryKey: ["retail", "admin-overview", user?.user_id],
    queryFn: () =>
      fetchApi<RetailAdminOverviewResponse>("/api/retail/admin/overview", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: Boolean(token && user?.role === "admin"),
    retry: false,
  });
}

export interface RetailProductsQueryParams {
  branchId: number | null;
  search: string;
  category: string;
  sortBy: "product_id" | "name" | "unit_price" | "quantity";
  sortDesc: boolean;
  limit: number;
  offset: number;
}

export function useRetailProducts(params: RetailProductsQueryParams) {
  const { token, isAuthenticated } = useRetailRole();
  const sp = new URLSearchParams();
  if (params.branchId !== null) sp.set("branch_id", String(params.branchId));
  if (params.search.trim()) sp.set("search", params.search.trim());
  if (params.category) sp.set("category", params.category);
  sp.set("sort_by", params.sortBy);
  sp.set("sort_desc", String(params.sortDesc));
  sp.set("limit", String(params.limit));
  sp.set("offset", String(params.offset));

  return useQuery({
    queryKey: ["retail", "products", params],
    queryFn: () =>
      fetchApi<RetailProductListResponse>(`/api/retail/products?${sp.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: isAuthenticated && Boolean(token),
  });
}

export function useRetailProductDetail(productId: number, branchId: number | null) {
  const { token, isAuthenticated } = useRetailRole();
  const qs = branchId !== null ? `?branch_id=${branchId}` : "";
  return useQuery({
    queryKey: ["retail", "product", productId, branchId],
    queryFn: () =>
      fetchApi<RetailProductDetailResponse>(`/api/retail/products/${productId}${qs}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: isAuthenticated && Boolean(token) && productId > 0,
  });
}

export function useValidateCart() {
  const { token } = useRetailRole();
  return useMutation({
    mutationFn: (payload: { branch_id: number; items: { product_id: number; quantity: number }[] }) =>
      fetchApi<CartValidateResponse>("/api/retail/cart/validate", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: JSON.stringify(payload),
      }),
  });
}

export function useCheckout() {
  const { token } = useRetailRole();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      branch_id: number;
      customer_name: string;
      customer_email: string;
      payment_method: "demo_card" | "demo_cod";
      items: { product_id: number; quantity: number }[];
    }) =>
      fetchApi<CheckoutResponse>("/api/retail/checkout", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: JSON.stringify(payload),
      }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["retail"] });
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["workload"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useCustomerOrders(params: {
  status: string;
  limit: number;
  offset: number;
}) {
  const { token, isAuthenticated, user } = useRetailRole();
  const sp = new URLSearchParams();
  if (params.status) sp.set("status", params.status);
  sp.set("limit", String(params.limit));
  sp.set("offset", String(params.offset));

  return useQuery({
    queryKey: ["retail", "orders", user?.user_id, params],
    queryFn: () =>
      fetchApi<CustomerOrderListResponse>(`/api/retail/orders?${sp.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: isAuthenticated && Boolean(token),
  });
}

export function useCustomerOrderDetail(orderId: number, branchId: number | null) {
  const { token, isAuthenticated, user } = useRetailRole();
  const qs = branchId !== null ? `?branch_id=${branchId}` : "";
  return useQuery({
    queryKey: ["retail", "order", user?.user_id, orderId, branchId],
    queryFn: () =>
      fetchApi<CustomerOrderDetailResponse>(`/api/retail/orders/${orderId}${qs}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: isAuthenticated && Boolean(token) && orderId > 0,
  });
}

export function useAdminOrders(params: {
  search: string;
  status: string;
  branchId: number | null;
  limit: number;
  offset: number;
}) {
  const { token, user } = useRetailRole();
  const sp = new URLSearchParams();
  if (params.search.trim()) sp.set("search", params.search.trim());
  if (params.status) sp.set("status", params.status);
  if (params.branchId !== null) sp.set("branch_id", String(params.branchId));
  sp.set("limit", String(params.limit));
  sp.set("offset", String(params.offset));

  return useQuery({
    queryKey: ["retail", "admin-orders", user?.user_id, params],
    queryFn: () =>
      fetchApi<AdminOrderListResponse>(`/api/retail/admin/orders?${sp.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: Boolean(token && user?.role === "admin"),
  });
}

export function useAdminOrderDetail(orderId: number, branchId: number | null) {
  const { token, user } = useRetailRole();
  const qs = branchId !== null ? `?branch_id=${branchId}` : "";
  return useQuery({
    queryKey: ["retail", "admin-order", user?.user_id, orderId, branchId],
    queryFn: () =>
      fetchApi<CustomerOrderDetailResponse>(`/api/retail/admin/orders/${orderId}${qs}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: Boolean(token && user?.role === "admin") && orderId > 0,
  });
}

export function useUpdateAdminOrderStatus() {
  const { token } = useRetailRole();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { orderId: number; branch_id: number; status: ValidDbOrderStatus }) =>
      fetchApi<AdminOrderStatusUpdateResponse>(`/api/retail/admin/orders/${payload.orderId}/status`, {
        method: "PATCH",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: JSON.stringify({ branch_id: payload.branch_id, status: payload.status }),
      }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["retail"] });
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["workload"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useAdminBranches() {
  const { token, user } = useRetailRole();
  return useQuery({
    queryKey: ["retail", "admin-branches", user?.user_id],
    queryFn: () =>
      fetchApi<AdminBranchDetail[]>("/api/retail/admin/branches", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }),
    enabled: Boolean(token && user?.role === "admin"),
  });
}

export function useAdminBranchInventory(
  branchId: number,
  params: {
    search: string;
    category: string;
    lowStockOnly: boolean;
    limit: number;
    offset: number;
  }
) {
  const { token, user } = useRetailRole();
  const sp = new URLSearchParams();
  if (params.search.trim()) sp.set("search", params.search.trim());
  if (params.category) sp.set("category", params.category);
  if (params.lowStockOnly) sp.set("low_stock_only", "true");
  sp.set("limit", String(params.limit));
  sp.set("offset", String(params.offset));

  return useQuery({
    queryKey: ["retail", "admin-branch-inventory", user?.user_id, branchId, params],
    queryFn: () =>
      fetchApi<AdminBranchInventoryResponse>(
        `/api/retail/admin/branches/${branchId}/inventory?${sp.toString()}`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        }
      ),
    enabled: Boolean(token && user?.role === "admin") && branchId > 0,
  });
}

export function useUpdateAdminInventory() {
  const { token } = useRetailRole();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { branchId: number; productId: number; quantity: number; reorder_level?: number }) =>
      fetchApi<AdminInventoryUpdateResponse>(
        `/api/retail/admin/branches/${payload.branchId}/inventory/${payload.productId}`,
        {
          method: "PATCH",
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: JSON.stringify({
            quantity: payload.quantity,
            reorder_level: payload.reorder_level,
          }),
        }
      ),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["retail"] });
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["workload"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}
