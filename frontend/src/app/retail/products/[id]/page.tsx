"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, ShoppingCart } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { ErrorState, LoadingState } from "@/components/ui/state-banner";
import { useCart } from "@/components/retail/cart-context";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useRetailRole } from "@/components/retail/role-context";
import { useRetailBranches, useRetailProductDetail } from "@/hooks/use-retail";
import { formatMs } from "@/lib/utils";

export default function RetailProductDetailPage() {
  const params = useParams<{ id: string }>();
  const productId = Number(params.id);
  const { selectedBranchId, setSelectedBranchId } = useRetailRole();
  const { addItem } = useCart();
  const branchesQuery = useRetailBranches();
  const detailQuery = useRetailProductDetail(productId, selectedBranchId);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Link href="/retail/catalog">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Catalog
          </Button>
        </Link>
        <Badge variant="neutral">Branch #{selectedBranchId}</Badge>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
        {detailQuery.isLoading ? (
          <LoadingState label="Loading product details and branch availability..." />
        ) : detailQuery.error ? (
          <ErrorState title="Could not load product" message={detailQuery.error.message} />
        ) : detailQuery.data ? (
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="neutral">{detailQuery.data.product.category}</Badge>
                  <span className="font-mono text-xs text-slate-400">{detailQuery.data.product.sku}</span>
                </div>
                <CardTitle className="pt-1 text-xl text-slate-100">
                  {detailQuery.data.product.name}
                </CardTitle>
                <CardDescription>
                  {detailQuery.data.product.description ??
                    `Retail catalog item in ${detailQuery.data.product.category}.`}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="text-2xl font-bold text-cyan-300">
                  ${detailQuery.data.product.unit_price.toFixed(2)}
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Product ID</p>
                    <p className="mt-1 font-mono text-slate-200">{detailQuery.data.product.product_id}</p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    <p className="text-slate-400">Status</p>
                    <p className="mt-1 font-mono text-slate-200">
                      {detailQuery.data.product.is_active ? "Active" : "Inactive"}
                    </p>
                  </div>
                </div>

                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3 text-slate-300">
                  <p className="font-medium text-slate-200">Query Routing & Cache</p>
                  <p className="mt-1 text-slate-400">{detailQuery.data.routing.reason}</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Badge variant={detailQuery.data.routing.cache_hit ? "success" : "default"}>
                      {detailQuery.data.routing.cache_hit
                        ? "Cache Hit"
                        : `Shard: ${detailQuery.data.routing.selected_shards.join(", ")}`}
                    </Badge>
                    <Badge variant="neutral">{formatMs(detailQuery.data.routing.duration_ms)}</Badge>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Branch Availability</CardTitle>
                <CardDescription>Check stock at another branch</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div>
                  <label className="mb-1 block text-[11px] text-slate-400">Selected Branch</label>
                  <Select
                    value={String(selectedBranchId)}
                    onChange={(e) => setSelectedBranchId(Number(e.target.value))}
                  >
                    {!branchesQuery.data || branchesQuery.data.length === 0 ? (
                      <option value={String(selectedBranchId)}>Branch #{selectedBranchId}</option>
                    ) : (
                      branchesQuery.data.map((b) => (
                        <option key={b.branch_id} value={b.branch_id}>
                          {b.branch_code} — {b.name} ({b.city})
                        </option>
                      ))
                    )}
                  </Select>
                </div>

                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-4 space-y-2">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Quantity On Hand</span>
                    <span className="font-mono text-base font-semibold text-slate-100">
                      {detailQuery.data.product.quantity ?? "—"}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Reorder Level</span>
                    <span className="font-mono text-slate-300">
                      {detailQuery.data.product.reorder_level ?? "—"}
                    </span>
                  </div>
                  <div className="flex justify-between pt-1">
                    <span className="text-slate-400">Availability</span>
                    <Badge
                      variant={
                        detailQuery.data.product.stock_status === "out_of_stock"
                          ? "danger"
                          : detailQuery.data.product.stock_status === "low_stock"
                            ? "warning"
                            : "success"
                      }
                    >
                      {detailQuery.data.product.stock_status ?? "Unknown"}
                    </Badge>
                  </div>
                </div>

                <div className="space-y-2 pt-2">
                  <Button
                    className="w-full"
                    disabled={detailQuery.data.product.stock_status === "out_of_stock"}
                    onClick={() =>
                      addItem({
                        product_id: detailQuery.data.product.product_id,
                        sku: detailQuery.data.product.sku,
                        name: detailQuery.data.product.name,
                        category: detailQuery.data.product.category,
                        unit_price: detailQuery.data.product.unit_price,
                      })
                    }
                  >
                    <ShoppingCart className="h-3.5 w-3.5" />
                    Add to Cart
                  </Button>
                  <Link href="/retail/cart" className="block">
                    <Button variant="secondary" className="w-full">
                      View Cart
                    </Button>
                  </Link>
                </div>
              </CardContent>
            </Card>
          </div>
        ) : null}
      </RequireRetailAuth>
    </div>
  );
}
