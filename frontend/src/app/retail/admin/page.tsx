"use client";

import * as React from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, DollarSign, Package, Search, ShoppingBag } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState, MetricCard } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useRetailRole } from "@/components/retail/role-context";
import { useAdminOrders, useRetailAdminOverview, useRetailBranches } from "@/hooks/use-retail";
import { formatNumber } from "@/lib/utils";

function statusVariant(status: string): "default" | "success" | "warning" | "danger" | "neutral" {
  if (status === "delivered") return "success";
  if (status === "paid" || status === "shipped") return "default";
  if (status === "pending") return "warning";
  if (status === "cancelled") return "danger";
  return "neutral";
}

export default function RetailAdminPage() {
  const { role } = useRetailRole();
  const adminQuery = useRetailAdminOverview();
  const branchesQuery = useRetailBranches();

  const [search, setSearch] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState("");
  const [branchFilter, setBranchFilter] = React.useState<string>("");
  const [offset, setOffset] = React.useState(0);
  const limit = 12;

  const ordersQuery = useAdminOrders({
    search,
    status: statusFilter,
    branchId: branchFilter ? Number(branchFilter) : null,
    limit,
    offset,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">Retail Administration</h1>
          <p className="mt-1 text-xs text-slate-400">
            Live retail revenue, low-stock alerts, and sharded order status management.
          </p>
        </div>
        <Badge variant={role === "admin" ? "warning" : "neutral"}>Role: {role}</Badge>
      </div>

      <RequireRetailAuth allowedRoles={["admin"]}>
        {adminQuery.isLoading ? (
          <LoadingState label="Loading retail administration metrics..." />
        ) : adminQuery.error ? (
          <ErrorState title="Admin overview error" message={adminQuery.error.message} />
        ) : adminQuery.data ? (
          <>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <MetricCard
                label="Total Orders"
                value={formatNumber(adminQuery.data.total_orders)}
                hint={`Across ${adminQuery.data.total_branches} branches`}
                icon={<Package className="h-4 w-4 text-cyan-400" />}
              />
              <MetricCard
                label="Total Revenue"
                value={`$${formatNumber(Math.round(adminQuery.data.total_revenue))}`}
                hint={`Strategy: ${(adminQuery.data.active_strategy ?? "N/A").toUpperCase()}`}
                icon={<DollarSign className="h-4 w-4 text-emerald-400" />}
              />
              <MetricCard
                label="Catalog Products"
                value={formatNumber(adminQuery.data.total_products)}
                hint={`Cache: ${adminQuery.data.cache_policy}`}
                icon={<ShoppingBag className="h-4 w-4 text-cyan-400" />}
              />
              <MetricCard
                label="Low-Stock Items"
                value={formatNumber(adminQuery.data.low_stock_items)}
                hint="quantity <= reorder_level"
                icon={<AlertTriangle className="h-4 w-4 text-amber-400" />}
              />
            </div>

            <Card>
              <CardHeader>
                <CardTitle>Order Management</CardTitle>
                <CardDescription>Search, filter, and inspect or update orders across shards</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="relative">
                    <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                    <Input
                      className="pl-8"
                      placeholder="Order ID, customer name, or email"
                      value={search}
                      onChange={(e) => {
                        setSearch(e.target.value);
                        setOffset(0);
                      }}
                    />
                  </div>
                  <Select
                    value={statusFilter}
                    onChange={(e) => {
                      setStatusFilter(e.target.value);
                      setOffset(0);
                    }}
                  >
                    <option value="">All Statuses</option>
                    <option value="pending">pending</option>
                    <option value="paid">paid</option>
                    <option value="shipped">shipped</option>
                    <option value="delivered">delivered</option>
                    <option value="cancelled">cancelled</option>
                  </Select>
                  <Select
                    value={branchFilter}
                    onChange={(e) => {
                      setBranchFilter(e.target.value);
                      setOffset(0);
                    }}
                  >
                    <option value="">All Branches</option>
                    {(branchesQuery.data ?? []).map((b) => (
                      <option key={b.branch_id} value={b.branch_id}>
                        {b.branch_code} — {b.city}
                      </option>
                    ))}
                  </Select>
                </div>

                {ordersQuery.isLoading ? (
                  <LoadingState label="Querying orders across shards..." />
                ) : ordersQuery.error ? (
                  <ErrorState title="Could not load orders" message={ordersQuery.error.message} />
                ) : !ordersQuery.data || ordersQuery.data.items.length === 0 ? (
                  <EmptyState
                    title="No matching orders"
                    description="Try adjusting your search or status/branch filters."
                  />
                ) : (
                  <>
                    <div className="overflow-auto rounded-lg border border-slate-800">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-900 text-slate-400">
                          <tr>
                            <th className="px-3 py-2">Order</th>
                            <th className="px-3 py-2">Customer</th>
                            <th className="px-3 py-2">Branch / Shard</th>
                            <th className="px-3 py-2">Date</th>
                            <th className="px-3 py-2">Status</th>
                            <th className="px-3 py-2 text-right">Total</th>
                            <th className="px-3 py-2 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80">
                          {ordersQuery.data.items.map((ord) => (
                            <tr key={`${ord.branch_id}-${ord.order_id}`} className="hover:bg-slate-900/40">
                              <td className="px-3 py-2 font-mono text-slate-100">#{ord.order_id}</td>
                              <td className="px-3 py-2">
                                <p className="text-slate-200">{ord.customer_name}</p>
                                <p className="text-[11px] text-slate-500">{ord.customer_email ?? "—"}</p>
                              </td>
                              <td className="px-3 py-2 text-slate-300">
                                #{ord.branch_id} <span className="font-mono text-slate-500">({ord.shard_name})</span>
                              </td>
                              <td className="px-3 py-2 text-slate-400">
                                {new Date(ord.order_date).toLocaleDateString()}
                              </td>
                              <td className="px-3 py-2">
                                <Badge variant={statusVariant(ord.status)}>{ord.status}</Badge>
                              </td>
                              <td className="px-3 py-2 text-right font-mono text-cyan-300">
                                ${ord.total_amount.toFixed(2)}
                              </td>
                              <td className="px-3 py-2 text-right">
                                <Link href={`/retail/admin/orders/${ord.order_id}?branch_id=${ord.branch_id}`}>
                                  <Button variant="secondary" size="sm">
                                    Manage
                                    <ArrowRight className="h-3.5 w-3.5" />
                                  </Button>
                                </Link>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="flex items-center justify-between text-xs">
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={offset === 0}
                        onClick={() => setOffset(Math.max(0, offset - limit))}
                      >
                        Previous
                      </Button>
                      <span className="font-mono text-slate-400">
                        {formatNumber(ordersQuery.data.total)} total · Page {Math.floor(offset / limit) + 1}
                      </span>
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={offset + limit >= ordersQuery.data.total}
                        onClick={() => setOffset(offset + limit)}
                      >
                        Next
                      </Button>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </>
        ) : null}
      </RequireRetailAuth>
    </div>
  );
}
