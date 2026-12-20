# NEXUS Retail — Architecture Foundation

## Overview

NEXUS Retail extends the existing NEXUS DB web application (`Next.js + FastAPI + PostgreSQL + MongoDB`) with customer-facing and administrator-facing retail workflows while preserving all DB optimization modules and existing datasets.

```
Next.js App Router (frontend/src/app/)
  ├── DB Optimization: /, /sharding, /query, /cache, /workload, /benchmarks
  └── NEXUS Retail:    /retail, /retail/catalog, /retail/orders, /retail/admin
         │  TanStack Query + X-Nexus-Role header (customer | admin)
         ▼
FastAPI Backend (nexus_db/api/)
  ├── Existing routes: /api/health, /api/sharding/*, /api/query/*, /api/cache/*, /api/workload/*, /api/benchmarks/*
  └── Retail routes:   /api/retail/status, /api/retail/branches, /api/retail/admin/overview
         │
         ▼
RetailService ──► Shared NexusService (QueryRouter, CacheManager, WorkloadMonitor)
         │
         ▼
Existing PostgreSQL Tables (branches, products, inventory, orders, order_items)
```

## Design Decisions

1. **Zero Schema or Engine Duplication:** Retail reuses the existing 5 PostgreSQL tables (`branches`, `products`, `inventory`, `orders`, `order_items`) and routes reads through `QueryRouter` + `CacheManager`.
2. **Role-Based Access Foundation:**
   - `nexus_db/api/retail/roles.py` resolves `X-Nexus-Role` (`customer` or `admin`) and enforces `require_admin_role` (`403 Forbidden`) on `/api/retail/admin/*` endpoints.
   - `RoleProvider` in the Next.js app provides a sidebar role switcher and branch context without affecting DB Optimization routes.
3. **Observable Workload Telemetry:** Retail reads pass through `QueryRouter`, automatically recording `WorkloadEvent`s in `WorkloadMonitor` and optional `MongoTelemetryStore` so customer/admin traffic appears live in Workload Intelligence.
4. **Planned Transactional Writes & Cache Invalidation (Future Tasks):**
   - **Order Placement:** Route by `branch_id` to the target shard, validate and decrement `inventory.quantity` (`CHECK quantity >= 0`) + insert `orders` + `order_items` inside a single `get_connection()` transaction (atomic rollback on insufficient stock).
   - **Inventory Restock (Admin):** Update `inventory` on the branch's shard inside a transaction.
   - **Cache Consistency:** Immediately call `CacheManager.invalidate_table("inventory")`, `invalidate_table("orders")`, and `invalidate_table("order_items")` after committed writes so stale read caches are evicted.
   - **Source Sync Strategy:** Keep `public` or shard-level writes explicitly documented and consistent if benchmark baselines are re-run later.

## Implemented Endpoints
- **Auth:** `POST /api/retail/auth/register`, `POST /api/retail/auth/login`, `POST /api/retail/auth/logout`, `GET /api/retail/auth/me`.
- **Storefront & Catalog:** `GET /api/retail/status`, `GET /api/retail/branches`, `GET /api/retail/products` (search, category, sort, pagination, branch availability via `QueryRouter` + `CacheManager`), `GET /api/retail/products/{product_id}`.
- **Cart & Checkout:** `POST /api/retail/cart/validate`, `POST /api/retail/checkout` (atomic `FOR UPDATE` inventory lock + `orders`/`order_items` insert on the branch's shard, automatic cache table invalidation, and `WorkloadMonitor` write telemetry; demo payment methods only).
- **Customer Orders:** `GET /api/retail/orders`, `GET /api/retail/orders/{order_id}` (ownership-enforced by authenticated `customer_email`, supports `pending`, `processing` (`paid`/`shipped`), `delivered`, and `cancelled` tracking stages, pagination, and `WorkloadMonitor` telemetry).
- **Admin:** `GET /api/retail/admin/overview` (real order, revenue, product, and low-stock metrics), `GET /api/retail/admin/orders`, `GET /api/retail/admin/orders/{order_id}`, `PATCH /api/retail/admin/orders/{order_id}/status`, `GET /api/retail/admin/branches` (all 50 branches), `GET /api/retail/admin/branches/{branch_id}/inventory`, `PATCH /api/retail/admin/branches/{branch_id}/inventory/{product_id}` — all protected by `require_admin_user` with automatic cache invalidation and `WorkloadMonitor` + MongoDB telemetry.

## Monitoring, Telemetry & Dashboard Integration
- **Shared Engine Instances:** `RetailService` operates on the singleton `NexusService` (`app.state.nexus_service`), sharing `QueryRouter`, `CacheManager`, `WorkloadMonitor`, `HotspotDetector`, `OptimizationAdvisor`, and `MongoTelemetryStore` across all Retail and DB dashboard requests.
- **Read & Write Telemetry:**
  - Catalog searches, product views, and branch inventory lookups route through `QueryRouter` (`inventory_lookup`, `reference_products`) or record `WorkloadMonitor.record(...)` (`validate_cart`, `orders_by_branch`, `orders_search`) with execution latency, shard placement, `branch_id`, `product_id`, and cache hit/miss status.
  - Transactional writes (`retail_checkout`, `retail_order_status_update`, `admin_inventory_update`) record `WorkloadMonitor.record_write(...)` with execution latency, target shard, `branch_id`, optional `product_id`, and success/error status, and invalidate affected `inventory`, `products`, `orders`, and `order_items` cache entries.
- **MongoDB & Offline Fallback:** Every `WorkloadEvent` is persisted to `MongoTelemetryStore` (`workload_events` collection); if MongoDB is unavailable, `telemetry_failures` increments without interrupting retail or dashboard endpoints.
- **Dashboard Visibility:** Live retail read/write counts, cache hits/misses/invalidations, operation breakdown, popular products, branch traffic, hotspot findings, and optimization recommendations are surfaced directly in `/api/overview`, `/api/workload/*`, the NEXUS DB Overview page (`/`), and Workload Intelligence (`/workload`).
