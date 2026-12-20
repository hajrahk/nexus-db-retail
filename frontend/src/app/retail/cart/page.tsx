"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Minus, Plus, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState } from "@/components/ui/state-banner";
import { useCart } from "@/components/retail/cart-context";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useRetailRole } from "@/components/retail/role-context";
import { useRetailBranches, useValidateCart } from "@/hooks/use-retail";

export default function RetailCartPage() {
  const { items, subtotal, updateQuantity, removeItem, clearCart } = useCart();
  const { selectedBranchId, setSelectedBranchId } = useRetailRole();
  const branchesQuery = useRetailBranches();
  const validateMutation = useValidateCart();

  const handleValidate = () => {
    if (items.length === 0) return;
    validateMutation.mutate({
      branch_id: selectedBranchId,
      items: items.map((i) => ({ product_id: i.product_id, quantity: i.quantity })),
    });
  };

  const validation = validateMutation.data;
  const issueByPid = new Map(validation?.items.map((l) => [l.product_id, l]) ?? []);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">Shopping Cart</h1>
          <p className="mt-1 text-xs text-slate-400">
            Review items, adjust quantities, and validate branch inventory before checkout.
          </p>
        </div>
        <Badge variant="neutral">Branch #{selectedBranchId}</Badge>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
        {items.length === 0 ? (
          <EmptyState
            title="Your cart is empty"
            description="Browse the Retail Catalog to add products to your cart."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader className="flex flex-row items-center justify-between">
                <div>
                  <CardTitle>Cart Items ({items.length})</CardTitle>
                  <CardDescription>Persisted across refreshes</CardDescription>
                </div>
                <Button variant="ghost" size="sm" onClick={clearCart}>
                  Clear Cart
                </Button>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {items.map((item) => {
                  const v = issueByPid.get(item.product_id);
                  return (
                    <div
                      key={item.product_id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-[#090E17] p-3"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="font-medium text-slate-100">{item.name}</p>
                        <p className="font-mono text-[11px] text-slate-400">
                          {item.sku} · ${item.unit_price.toFixed(2)} each
                        </p>
                        {v ? (
                          <p className={`mt-1 text-[11px] ${v.in_stock ? "text-emerald-400" : "text-rose-400"}`}>
                            {v.in_stock
                              ? `Available at branch #${selectedBranchId}: ${v.available_quantity}`
                              : v.issue}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex items-center gap-2">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => updateQuantity(item.product_id, item.quantity - 1)}
                        >
                          <Minus className="h-3 w-3" />
                        </Button>
                        <span className="w-8 text-center font-mono text-slate-100">{item.quantity}</span>
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() => updateQuantity(item.product_id, item.quantity + 1)}
                        >
                          <Plus className="h-3 w-3" />
                        </Button>
                      </div>

                      <div className="w-24 text-right font-mono font-semibold text-cyan-300">
                        ${(item.unit_price * item.quantity).toFixed(2)}
                      </div>

                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => removeItem(item.product_id)}
                        aria-label={`Remove ${item.name}`}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-rose-400" />
                      </Button>
                    </div>
                  );
                })}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Order Summary</CardTitle>
                <CardDescription>Validate stock for your selected branch</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Fulfillment Branch</label>
                  <Select
                    value={String(selectedBranchId)}
                    onChange={(e) => setSelectedBranchId(Number(e.target.value))}
                  >
                    {!branchesQuery.data || branchesQuery.data.length === 0 ? (
                      <option value={String(selectedBranchId)}>Branch #{selectedBranchId}</option>
                    ) : (
                      branchesQuery.data.map((b) => (
                        <option key={b.branch_id} value={b.branch_id}>
                          {b.branch_code} — {b.city}
                        </option>
                      ))
                    )}
                  </Select>
                </div>

                <div className="space-y-1.5 border-t border-slate-800 pt-3">
                  <div className="flex justify-between text-slate-400">
                    <span>Subtotal</span>
                    <span className="font-mono text-slate-200">${subtotal.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between text-sm font-semibold text-slate-100">
                    <span>Total</span>
                    <span className="font-mono text-cyan-300">${subtotal.toFixed(2)}</span>
                  </div>
                </div>

                {validateMutation.error ? (
                  <ErrorState title="Validation Failed" message={validateMutation.error.message} />
                ) : null}

                {validation ? (
                  <div
                    className={`rounded-lg border px-3 py-2 text-[11px] ${
                      validation.valid
                        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                        : "border-rose-500/30 bg-rose-500/10 text-rose-300"
                    }`}
                  >
                    {validation.valid
                      ? "All items are in stock for this branch."
                      : "One or more items exceed available branch stock."}
                  </div>
                ) : null}

                <div className="space-y-2">
                  <Button
                    variant="secondary"
                    className="w-full"
                    onClick={handleValidate}
                    disabled={validateMutation.isPending}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {validateMutation.isPending ? "Checking Stock..." : "Check Branch Stock"}
                  </Button>
                  <Link href="/retail/checkout" className="block">
                    <Button className="w-full">
                      Proceed to Checkout
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          </div>
        )}
      </RequireRetailAuth>
    </div>
  );
}
