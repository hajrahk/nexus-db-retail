export type RetailRole = "customer" | "admin";

export interface RetailUser {
  user_id: number;
  email: string;
  full_name: string;
  role: RetailRole;
}

export interface RetailAuthResponse {
  access_token: string;
  token_type: string;
  expires_at: number;
  user: RetailUser;
}

export interface RetailStatusResponse {
  module: string;
  role: RetailRole;
  authenticated: boolean;
  postgres_ok: boolean;
  active_strategy: string | null;
  branches_count: number | null;
  products_count: number | null;
  planned_capabilities: string[];
}

export interface RetailBranchSummary {
  branch_id: number;
  branch_code: string;
  name: string;
  city: string;
  region: string;
}

export interface RetailAdminOverviewResponse {
  role: RetailRole;
  active_strategy: string | null;
  total_branches: number;
  total_products: number;
  total_orders: number;
  total_revenue: number;
  low_stock_items: number;
  cache_policy: string;
  observed_queries: number;
}

export interface RetailRoutingInfo {
  query_type: string;
  intent: string;
  execution_mode: "single_shard" | "scatter_gather";
  routing_strategy: string;
  selected_shards: string[];
  shards_contacted: number;
  reason: string;
  duration_ms: number;
  cache_hit: boolean;
}

export interface RetailProductItem {
  product_id: number;
  sku: string;
  name: string;
  category: string;
  unit_price: number;
  is_active: boolean;
  description: string | null;
  branch_id: number | null;
  quantity: number | null;
  reorder_level: number | null;
  stock_status: "in_stock" | "low_stock" | "out_of_stock" | null;
}

export interface RetailProductListResponse {
  items: RetailProductItem[];
  total: number;
  limit: number;
  offset: number;
  categories: string[];
  routing: RetailRoutingInfo;
}

export interface RetailProductDetailResponse {
  product: RetailProductItem;
  routing: RetailRoutingInfo;
}

export interface CartItem {
  product_id: number;
  sku: string;
  name: string;
  category: string;
  unit_price: number;
  quantity: number;
}

export interface CartValidatedLine {
  product_id: number;
  sku: string;
  name: string;
  unit_price: number;
  requested_quantity: number;
  available_quantity: number;
  line_subtotal: number;
  in_stock: boolean;
  issue: string | null;
}

export interface CartValidateResponse {
  branch_id: number;
  valid: boolean;
  items: CartValidatedLine[];
  subtotal: number;
  total: number;
}

export interface OrderConfirmationLine {
  line_no: number;
  product_id: number;
  sku: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_subtotal: number;
}

export interface CheckoutResponse {
  order_id: number;
  branch_id: number;
  shard_name: string;
  customer_name: string;
  customer_email: string;
  status: string;
  payment_method_label: string;
  total_amount: number;
  order_date: string;
  items: OrderConfirmationLine[];
  invalidated_cache_entries: number;
}

export type TrackingStage = "pending" | "processing" | "delivered" | "cancelled";

export interface CustomerOrderSummary {
  order_id: number;
  branch_id: number;
  branch_name: string;
  shard_name: string;
  status: string;
  tracking_stage: TrackingStage;
  order_date: string;
  total_amount: number;
}

export interface CustomerOrderListResponse {
  items: CustomerOrderSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface CustomerOrderDetailResponse {
  order: CustomerOrderSummary;
  customer_name: string;
  customer_email: string;
  items: OrderConfirmationLine[];
}

export type ValidDbOrderStatus = "pending" | "paid" | "shipped" | "delivered" | "cancelled";

export interface AdminOrderSummary {
  order_id: number;
  branch_id: number;
  branch_name: string;
  shard_name: string;
  customer_name: string;
  customer_email: string | null;
  status: string;
  tracking_stage: TrackingStage;
  order_date: string;
  total_amount: number;
}

export interface AdminOrderListResponse {
  items: AdminOrderSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminOrderStatusUpdateResponse {
  order: AdminOrderSummary;
  invalidated_cache_entries: number;
}

export interface AdminBranchDetail {
  branch_id: number;
  branch_code: string;
  name: string;
  city: string;
  region: string;
  opened_on: string;
  is_active: boolean;
  shard_name: string;
  low_stock_count: number;
}

export interface AdminInventoryItem {
  branch_id: number;
  product_id: number;
  sku: string;
  name: string;
  category: string;
  unit_price: number;
  quantity: number;
  reorder_level: number;
  stock_status: "in_stock" | "low_stock" | "out_of_stock";
  updated_at: string;
}

export interface AdminBranchInventoryResponse {
  branch: AdminBranchDetail;
  items: AdminInventoryItem[];
  total: number;
  limit: number;
  offset: number;
  categories: string[];
  routing: RetailRoutingInfo;
}

export interface AdminInventoryUpdateResponse {
  item: AdminInventoryItem;
  shard_name: string;
  invalidated_cache_entries: number;
}
