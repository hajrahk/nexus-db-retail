"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useCustomerOrders } from "@/hooks/use-retail";
import { formatNumber } from "@/lib/utils";

function stageVariant(stage: string): "default" | "success" | "warning" | "danger" | "neutral" {
  if (stage === "delivered") return "success";
  if (stage === "processing") return "default";
  if (stage === "pending") return "warning";
  if (stage === "cancelled") return "danger";
  return "neutral";
}

export default function RetailOrdersPage() {
  const [statusFilter, setStatusFilter] = React.useState("");
  const [offset, setOffset] = React.useState(0);
  const limit = 10;

  const ordersQuery = useCustomerOrders({ status: statusFilter, limit, offset });
  const data = ordersQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">My Orders</h1>
          <p className="mt-1 text-xs text-slate-400">
            Track your order status across branches (only your own orders are visible).
          </p>
        </div>
        <div className="w-44">
          <Select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
          >
            <option value="">All Statuses</option>
            <option value="pending">Pending</option>
            <option value="processing">Processing (Paid / Shipped)</option>
            <option value="delivered">Delivered</option>
            <option value="cancelled">Cancelled</option>
          </Select>
        </div>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
        {ordersQuery.isLoading ? (
          <LoadingState label="Loading your order history..." />
        ) : ordersQuery.error ? (
          <ErrorState title="Could not load orders" message={ordersQuery.error.message} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No orders found"
            description="Orders placed with your account email will appear here."
          />
        ) : (
          <Card>
            <CardHeader>
              <CardTitle>Order History ({formatNumber(data.total)} orders)</CardTitle>
              <CardDescription>Click an order to view purchased items and tracking progress</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="overflow-auto rounded-lg border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-900 text-slate-400">
                    <tr>
                      <th className="px-4 py-2.5">Order ID</th>
                      <th className="px-4 py-2.5">Date</th>
                      <th className="px-4 py-2.5">Branch</th>
                      <th className="px-4 py-2.5">Status</th>
                      <th className="px-4 py-2.5 text-right">Total</th>
                      <th className="px-4 py-2.5 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {data.items.map((ord) => (
                      <tr key={`${ord.branch_id}-${ord.order_id}`} className="hover:bg-slate-900/40">
                        <td className="px-4 py-2.5 font-mono text-slate-100">#{ord.order_id}</td>
                        <td className="px-4 py-2.5 text-slate-400">
                          {new Date(ord.order_date).toLocaleString()}
                        </td>
                        <td className="px-4 py-2.5 text-slate-300">
                          {ord.branch_name} <span className="font-mono text-slate-500">(#{ord.branch_id})</span>
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge variant={stageVariant(ord.tracking_stage)}>
                            {ord.tracking_stage} ({ord.status})
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right font-mono font-semibold text-cyan-300">
                          ${ord.total_amount.toFixed(2)}
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          <Link href={`/retail/orders/${ord.order_id}?branch_id=${ord.branch_id}`}>
                            <Button variant="secondary" size="sm">
                              Track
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
                  Page {Math.floor(offset / limit) + 1} of {Math.max(1, Math.ceil(data.total / limit))}
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={offset + limit >= data.total}
                  onClick={() => setOffset(offset + limit)}
                >
                  Next
                </Button>
              </div>
            </CardContent>
          </Card>
        )}
      </RequireRetailAuth>
    </div>
  );
}
