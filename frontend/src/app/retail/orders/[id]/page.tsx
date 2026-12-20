"use client";

import * as React from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ErrorState, LoadingState } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useCustomerOrderDetail } from "@/hooks/use-retail";

const STEPS = [
  { key: "pending", label: "Pending" },
  { key: "processing", label: "Processing" },
  { key: "delivered", label: "Delivered" },
] as const;

export default function RetailOrderDetailPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const orderId = Number(params.id);
  const branchParam = searchParams.get("branch_id");
  const branchId = branchParam ? Number(branchParam) : null;

  const detailQuery = useCustomerOrderDetail(orderId, branchId);
  const data = detailQuery.data;

  const activeIdx =
    data?.order.tracking_stage === "delivered"
      ? 2
      : data?.order.tracking_stage === "processing"
        ? 1
        : 0;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/retail/orders">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to My Orders
          </Button>
        </Link>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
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
                    <CardTitle className="text-lg">Order #{data.order.order_id}</CardTitle>
                    <CardDescription>
                      Placed on {new Date(data.order.order_date).toLocaleString()} · {data.order.branch_name} (
                      {data.order.shard_name})
                    </CardDescription>
                  </div>
                  <Badge variant={data.order.tracking_stage === "cancelled" ? "danger" : "default"}>
                    {data.order.tracking_stage.toUpperCase()} ({data.order.status})
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-5 text-xs">
                {data.order.tracking_stage === "cancelled" ? (
                  <div className="flex items-center gap-2 rounded-lg border border-rose-500/30 bg-rose-950/20 p-3 text-rose-200">
                    <XCircle className="h-4 w-4 text-rose-400" />
                    <span>This order has been cancelled.</span>
                  </div>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-3">
                    {STEPS.map((step, idx) => {
                      const done = idx <= activeIdx;
                      return (
                        <div
                          key={step.key}
                          className={`flex items-center gap-2 rounded-lg border p-3 ${
                            done
                              ? "border-cyan-500/40 bg-cyan-500/10 text-cyan-200"
                              : "border-slate-800 bg-[#090E17] text-slate-500"
                          }`}
                        >
                          <CheckCircle2 className={`h-4 w-4 ${done ? "text-cyan-400" : "text-slate-600"}`} />
                          <span className="font-medium">{step.label}</span>
                        </div>
                      );
                    })}
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Customer</p>
                    <p className="mt-1 text-slate-200">{data.customer_name}</p>
                    <p className="text-slate-400">{data.customer_email}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Branch & Shard</p>
                    <p className="mt-1 text-slate-200">
                      Branch #{data.order.branch_id} ({data.order.shard_name})
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Order Total</p>
                    <p className="mt-1 font-mono text-lg font-semibold text-cyan-300">
                      ${data.order.total_amount.toFixed(2)}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Purchased Items ({data.items.length})</CardTitle>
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
