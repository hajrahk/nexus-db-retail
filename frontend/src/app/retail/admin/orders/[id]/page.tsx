"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, Save } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { ErrorState, LoadingState } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useAdminOrderDetail, useUpdateAdminOrderStatus } from "@/hooks/use-retail";
import type { ValidDbOrderStatus } from "@/types/retail";

export default function RetailAdminOrderDetailPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const orderId = Number(params.id);
  const branchParam = searchParams.get("branch_id");
  const branchId = branchParam ? Number(branchParam) : null;

  const detailQuery = useAdminOrderDetail(orderId, branchId);
  const updateMutation = useUpdateAdminOrderStatus();
  const [statusOverride, setStatusOverride] = React.useState<ValidDbOrderStatus | null>(null);

  const data = detailQuery.data;
  const currentStatus = (statusOverride ?? data?.order.status ?? "pending") as ValidDbOrderStatus;

  const handleSave = () => {
    if (!data) return;
    updateMutation.mutate(
      { orderId: data.order.order_id, branch_id: data.order.branch_id, status: currentStatus },
      { onSuccess: () => setStatusOverride(null) }
    );
  };

  return (
    <div className="space-y-6">
      <div>
        <Link href="/retail/admin">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Retail Admin
          </Button>
        </Link>
      </div>

      <RequireRetailAuth allowedRoles={["admin"]}>
        {detailQuery.isLoading ? (
          <LoadingState label="Loading order details..." />
        ) : detailQuery.error ? (
          <ErrorState title="Could not load order" message={detailQuery.error.message} />
        ) : data ? (
          <>
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-lg">Admin Order #{data.order.order_id}</CardTitle>
                    <CardDescription>
                      {data.order.branch_name} ({data.order.shard_name}) ·{" "}
                      {new Date(data.order.order_date).toLocaleString()}
                    </CardDescription>
                  </div>
                  <Badge variant="default">{data.order.status}</Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Customer</p>
                    <p className="mt-1 text-slate-200">{data.customer_name}</p>
                    <p className="text-slate-400">{data.customer_email || "—"}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Order Total</p>
                    <p className="mt-1 font-mono text-lg font-semibold text-cyan-300">
                      ${data.order.total_amount.toFixed(2)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3 space-y-2">
                    <p className="text-slate-400">Update Order Status</p>
                    <div className="flex gap-2">
                      <Select
                        value={currentStatus}
                        onChange={(e) => setStatusOverride(e.target.value as ValidDbOrderStatus)}
                      >
                        <option value="pending">pending</option>
                        <option value="paid">paid</option>
                        <option value="shipped">shipped</option>
                        <option value="delivered">delivered</option>
                        <option value="cancelled">cancelled</option>
                      </Select>
                      <Button size="sm" onClick={handleSave} disabled={updateMutation.isPending}>
                        <Save className="h-3.5 w-3.5" />
                        Save
                      </Button>
                    </div>
                  </div>
                </div>

                {updateMutation.error ? (
                  <ErrorState title="Status Update Failed" message={updateMutation.error.message} />
                ) : null}
                {updateMutation.data ? (
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-emerald-300">
                    Updated status to <span className="font-mono">{updateMutation.data.order.status}</span> on{" "}
                    <span className="font-mono">{updateMutation.data.order.shard_name}</span> (invalidated{" "}
                    {updateMutation.data.invalidated_cache_entries} cache entries).
                  </div>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Order Line Items ({data.items.length})</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="overflow-auto rounded-lg border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-900 text-slate-400">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">SKU</th>
                        <th className="px-3 py-2">Product</th>
                        <th className="px-3 py-2 text-right">Qty</th>
                        <th className="px-3 py-2 text-right">Unit Price</th>
                        <th className="px-3 py-2 text-right">Subtotal</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                      {data.items.map((item) => (
                        <tr key={item.line_no}>
                          <td className="px-3 py-2 font-mono">{item.line_no}</td>
                          <td className="px-3 py-2 font-mono text-slate-400">{item.sku}</td>
                          <td className="px-3 py-2 text-slate-200">{item.name}</td>
                          <td className="px-3 py-2 text-right font-mono">{item.quantity}</td>
                          <td className="px-3 py-2 text-right font-mono">${item.unit_price.toFixed(2)}</td>
                          <td className="px-3 py-2 text-right font-mono text-cyan-300">
                            ${item.line_subtotal.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </>
        ) : null}
      </RequireRetailAuth>
    </div>
  );
}
