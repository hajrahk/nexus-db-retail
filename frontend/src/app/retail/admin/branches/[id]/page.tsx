"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Save, Search } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useAdminBranchInventory, useUpdateAdminInventory } from "@/hooks/use-retail";
import { formatMs, formatNumber } from "@/lib/utils";

export default function RetailAdminBranchInventoryPage() {
  const params = useParams<{ id: string }>();
  const branchId = Number(params.id);

  const [search, setSearch] = React.useState("");
  const [category, setCategory] = React.useState("");
  const [lowStockOnly, setLowStockOnly] = React.useState(false);
  const [offset, setOffset] = React.useState(0);
  const [draftQty, setDraftQty] = React.useState<Record<number, number>>({});
  const limit = 15;

  const invQuery = useAdminBranchInventory(branchId, {
    search,
    category,
    lowStockOnly,
    limit,
    offset,
  });
  const updateMutation = useUpdateAdminInventory();

  const data = invQuery.data;

  return (
    <div className="space-y-6">
      <div>
        <Link href="/retail/admin/branches">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Branches
          </Button>
        </Link>
      </div>

      <RequireRetailAuth allowedRoles={["admin"]}>
        {invQuery.isLoading ? (
          <LoadingState label="Loading branch inventory via QueryRouter..." />
        ) : invQuery.error ? (
          <ErrorState title="Could not load branch inventory" message={invQuery.error.message} />
        ) : data ? (
          <>
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-lg">
                      {data.branch.name} ({data.branch.branch_code})
                    </CardTitle>
                    <CardDescription>
                      {data.branch.city}, {data.branch.region} · Shard:{" "}
                      <span className="font-mono text-cyan-300">{data.branch.shard_name}</span> · Low-stock items:{" "}
                      {data.branch.low_stock_count}
                    </CardDescription>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={data.routing.cache_hit ? "success" : "default"}>
                      {data.routing.cache_hit ? "Cache Hit" : `Shard: ${data.routing.selected_shards.join(", ")}`}
                    </Badge>
                    <Badge variant="neutral">{formatMs(data.routing.duration_ms)}</Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                  <Input
                    className="pl-8"
                    placeholder="Search SKU or product name"
                    value={search}
                    onChange={(e) => {
                      setSearch(e.target.value);
                      setOffset(0);
                    }}
                  />
                </div>
                <Select
                  value={category}
                  onChange={(e) => {
                    setCategory(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All Categories</option>
                  {data.categories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </Select>
                <label className="flex items-center gap-2 rounded-lg border border-slate-800 bg-[#090E17] px-3 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={lowStockOnly}
                    onChange={(e) => {
                      setLowStockOnly(e.target.checked);
                      setOffset(0);
                    }}
                    className="accent-cyan-500"
                  />
                  Low Stock Only (quantity &le; reorder)
                </label>
              </CardContent>
            </Card>

            {updateMutation.error ? (
              <ErrorState title="Inventory Update Failed" message={updateMutation.error.message} />
            ) : null}
            {updateMutation.data ? (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-xs text-emerald-300">
                Updated {updateMutation.data.item.sku} on{" "}
                <span className="font-mono">{updateMutation.data.shard_name}</span> to quantity{" "}
                <span className="font-mono">{updateMutation.data.item.quantity}</span> (invalidated{" "}
                {updateMutation.data.invalidated_cache_entries} cache entries).
              </div>
            ) : null}

            {data.items.length === 0 ? (
              <EmptyState title="No inventory items found" description="Try clearing your filters." />
            ) : (
              <Card>
                <CardHeader>
                  <CardTitle>Inventory ({formatNumber(data.total)} items)</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="overflow-auto rounded-lg border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-900 text-slate-400">
                        <tr>
                          <th className="px-3 py-2">SKU</th>
                          <th className="px-3 py-2">Product</th>
                          <th className="px-3 py-2">Category</th>
                          <th className="px-3 py-2">Status</th>
                          <th className="px-3 py-2 text-right">Reorder</th>
                          <th className="px-3 py-2 text-right">Quantity</th>
                          <th className="px-3 py-2 text-right">Update</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {data.items.map((item) => {
                          const qtyVal = draftQty[item.product_id] ?? item.quantity;
                          return (
                            <tr key={item.product_id} className="hover:bg-slate-900/40">
                              <td className="px-3 py-2 font-mono text-slate-400">{item.sku}</td>
                              <td className="px-3 py-2 text-slate-100">{item.name}</td>
                              <td className="px-3 py-2 text-slate-400">{item.category}</td>
                              <td className="px-3 py-2">
                                <Badge
                                  variant={
                                    item.stock_status === "out_of_stock"
                                      ? "danger"
                                      : item.stock_status === "low_stock"
                                        ? "warning"
                                        : "success"
                                  }
                                >
                                  {item.stock_status}
                                </Badge>
                              </td>
                              <td className="px-3 py-2 text-right font-mono text-slate-400">
                                {item.reorder_level}
                              </td>
                              <td className="px-3 py-2 text-right">
                                <Input
                                  type="number"
                                  min={0}
                                  className="ml-auto h-8 w-24 text-right font-mono"
                                  value={qtyVal}
                                  onChange={(e) =>
                                    setDraftQty((prev) => ({
                                      ...prev,
                                      [item.product_id]: Math.max(0, Number(e.target.value) || 0),
                                    }))
                                  }
                                />
                              </td>
                              <td className="px-3 py-2 text-right">
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  disabled={updateMutation.isPending}
                                  onClick={() =>
                                    updateMutation.mutate({
                                      branchId,
                                      productId: item.product_id,
                                      quantity: qtyVal,
                                    })
                                  }
                                >
                                  <Save className="h-3.5 w-3.5" />
                                  Save
                                </Button>
                              </td>
                            </tr>
                          );
                        })}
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
          </>
        ) : null}
      </RequireRetailAuth>
    </div>
  );
}
