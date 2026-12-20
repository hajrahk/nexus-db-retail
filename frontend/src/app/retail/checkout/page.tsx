"use client";

import * as React from "react";
import Link from "next/link";
import { CheckCircle2, CreditCard, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState } from "@/components/ui/state-banner";
import { useCart } from "@/components/retail/cart-context";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useRetailRole } from "@/components/retail/role-context";
import { useCheckout } from "@/hooks/use-retail";

export default function RetailCheckoutPage() {
  const { items, subtotal, clearCart } = useCart();
  const { user, selectedBranchId } = useRetailRole();
  const checkoutMutation = useCheckout();

  const [nameOverride, setNameOverride] = React.useState<string | null>(null);
  const [emailOverride, setEmailOverride] = React.useState<string | null>(null);
  const [paymentMethod, setPaymentMethod] = React.useState<"demo_card" | "demo_cod">("demo_card");

  const customerName = nameOverride ?? user?.full_name ?? "";
  const customerEmail = emailOverride ?? user?.email ?? "";

  const handlePlaceOrder = (e: React.FormEvent) => {
    e.preventDefault();
    if (items.length === 0) return;
    checkoutMutation.mutate(
      {
        branch_id: selectedBranchId,
        customer_name: customerName,
        customer_email: customerEmail,
        payment_method: paymentMethod,
        items: items.map((i) => ({ product_id: i.product_id, quantity: i.quantity })),
      },
      {
        onSuccess: () => {
          clearCart();
        },
      }
    );
  };

  const confirmation = checkoutMutation.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">Checkout</h1>
          <p className="mt-1 text-xs text-slate-400">
            Atomic PostgreSQL order placement routed to branch #{selectedBranchId}&apos;s shard.
          </p>
        </div>
        <Badge variant="neutral">Branch #{selectedBranchId}</Badge>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
        {confirmation ? (
          <Card className="border-emerald-500/30 bg-emerald-950/15">
            <CardHeader>
              <div className="flex items-center gap-2 text-emerald-300">
                <CheckCircle2 className="h-5 w-5" />
                <CardTitle className="text-emerald-200">Order Confirmed (#{confirmation.order_id})</CardTitle>
              </div>
              <CardDescription>
                Committed on <span className="font-mono text-cyan-300">{confirmation.shard_name}</span> · Invalidated{" "}
                {confirmation.invalidated_cache_entries} cache entries
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Customer</p>
                  <p className="mt-1 text-slate-100">{confirmation.customer_name}</p>
                  <p className="text-slate-400">{confirmation.customer_email}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Payment (Demo)</p>
                  <p className="mt-1 text-slate-100">{confirmation.payment_method_label}</p>
                  <p className="text-emerald-300">Status: {confirmation.status}</p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Total Charged (Demo)</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-cyan-300">
                    ${confirmation.total_amount.toFixed(2)}
                  </p>
                </div>
              </div>

              <div className="overflow-auto rounded-lg border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-900 text-slate-400">
                    <tr>
                      <th className="px-3 py-2">#</th>
                      <th className="px-3 py-2">Product</th>
                      <th className="px-3 py-2 text-right">Qty</th>
                      <th className="px-3 py-2 text-right">Unit Price</th>
                      <th className="px-3 py-2 text-right">Subtotal</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {confirmation.items.map((line) => (
                      <tr key={line.line_no}>
                        <td className="px-3 py-2 font-mono">{line.line_no}</td>
                        <td className="px-3 py-2 text-slate-200">{line.name}</td>
                        <td className="px-3 py-2 text-right font-mono">{line.quantity}</td>
                        <td className="px-3 py-2 text-right font-mono">${line.unit_price.toFixed(2)}</td>
                        <td className="px-3 py-2 text-right font-mono text-cyan-300">
                          ${line.line_subtotal.toFixed(2)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <Link href="/retail/catalog">
                <Button variant="secondary" size="sm">
                  Continue Shopping
                </Button>
              </Link>
            </CardContent>
          </Card>
        ) : items.length === 0 ? (
          <EmptyState
            title="No items to check out"
            description="Add items from the Retail Catalog before checking out."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Customer & Demo Payment Details</CardTitle>
                <CardDescription>
                  Demo checkout only — do not enter real payment card numbers.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <form onSubmit={handlePlaceOrder} className="space-y-4 text-xs">
                  {checkoutMutation.error ? (
                    <ErrorState title="Checkout Failed" message={checkoutMutation.error.message} />
                  ) : null}

                  <div className="grid gap-4 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] text-slate-400">Customer Name</label>
                      <Input
                        required
                        minLength={2}
                        value={customerName}
                        onChange={(e) => setNameOverride(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] text-slate-400">Customer Email</label>
                      <Input
                        type="email"
                        required
                        value={customerEmail}
                        onChange={(e) => setEmailOverride(e.target.value)}
                      />
                    </div>
                  </div>

                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Demo Payment Method</label>
                    <Select
                      value={paymentMethod}
                      onChange={(e) => setPaymentMethod(e.target.value as "demo_card" | "demo_cod")}
                    >
                      <option value="demo_card">Demo Card (Simulated Paid — No Real Card Stored)</option>
                      <option value="demo_cod">Cash on Delivery (Demo Pending)</option>
                    </Select>
                  </div>

                  <div className="flex items-center gap-2 rounded-lg border border-slate-800 bg-[#090E17] p-3 text-[11px] text-slate-400">
                    <ShieldCheck className="h-4 w-4 shrink-0 text-cyan-400" />
                    <span>
                      Inventory rows are locked with <code>FOR UPDATE</code> inside a PostgreSQL transaction on the
                      branch&apos;s shard to prevent overselling.
                    </span>
                  </div>

                  <Button type="submit" disabled={checkoutMutation.isPending}>
                    <CreditCard className="h-3.5 w-3.5" />
                    {checkoutMutation.isPending ? "Placing Order..." : `Place Demo Order ($${subtotal.toFixed(2)})`}
                  </Button>
                </form>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Order Summary ({items.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {items.map((item) => (
                  <div key={item.product_id} className="flex justify-between text-slate-300">
                    <span className="truncate pr-2">
                      {item.name} × {item.quantity}
                    </span>
                    <span className="font-mono">${(item.unit_price * item.quantity).toFixed(2)}</span>
                  </div>
                ))}
                <div className="flex justify-between border-t border-slate-800 pt-3 text-sm font-semibold text-slate-100">
                  <span>Total</span>
                  <span className="font-mono text-cyan-300">${subtotal.toFixed(2)}</span>
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </RequireRetailAuth>
    </div>
  );
}
