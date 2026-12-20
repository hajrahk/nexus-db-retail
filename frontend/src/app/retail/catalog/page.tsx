"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowRight, Search, ShoppingCart } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { useCart } from "@/components/retail/cart-context";
import { RequireRetailAuth } from "@/components/retail/require-auth";
import { useRetailRole } from "@/components/retail/role-context";
import { useRetailBranches, useRetailProducts } from "@/hooks/use-retail";
import { formatMs, formatNumber } from "@/lib/utils";
import type { RetailProductItem } from "@/types/retail";

function StockBadge({ item }: { item: RetailProductItem }) {
  if (!item.stock_status) {
    return <Badge variant="neutral">Select branch for stock</Badge>;
  }
  if (item.stock_status === "out_of_stock") {
    return <Badge variant="danger">Out of Stock (0)</Badge>;
  }
  if (item.stock_status === "low_stock") {
    return <Badge variant="warning">Low Stock ({item.quantity})</Badge>;
  }
  return <Badge variant="success">In Stock ({item.quantity})</Badge>;
}

export default function RetailCatalogPage() {
  const { selectedBranchId, setSelectedBranchId, role } = useRetailRole();
  const { addItem } = useCart();
  const branchesQuery = useRetailBranches();

  const [search, setSearch] = React.useState("");
  const [category, setCategory] = React.useState("");
  const [sortBy, setSortBy] = React.useState<"product_id" | "name" | "unit_price" | "quantity">("product_id");
  const [sortDesc, setSortDesc] = React.useState(false);
  const [offset, setOffset] = React.useState(0);
  const limit = 12;

  const productsQuery = useRetailProducts({
    branchId: selectedBranchId,
    search,
    category,
    sortBy,
    sortDesc,
    limit,
    offset,
  });

  const data = productsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">Retail Catalog</h1>
          <p className="mt-1 text-xs text-slate-400">
            Browse products and live branch stock availability routed via QueryRouter & CacheManager.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="neutral">Branch #{selectedBranchId}</Badge>
          <Badge variant={role === "admin" ? "warning" : "default"}>{role}</Badge>
        </div>
      </div>

      <RequireRetailAuth allowedRoles={["customer", "admin"]}>
        <Card>
          <CardHeader>
            <CardTitle>Search, Filter & Branch Selection</CardTitle>
            <CardDescription>Stock levels reflect the selected branch&apos;s logical shard</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Branch</label>
              <Select
                value={String(selectedBranchId)}
                onChange={(e) => {
                  setSelectedBranchId(Number(e.target.value));
                  setOffset(0);
                }}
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

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Search (Name or SKU)</label>
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-500" />
                <Input
                  className="pl-8"
                  placeholder="e.g. Earbuds or SKU-000010"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setOffset(0);
                  }}
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Category</label>
              <Select
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value);
                  setOffset(0);
                }}
              >
                <option value="">All Categories</option>
                {(data?.categories ?? []).map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Sort By</label>
              <Select
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value as "product_id" | "name" | "unit_price" | "quantity");
                  setOffset(0);
                }}
              >
                <option value="product_id">Product ID</option>
                <option value="name">Name</option>
                <option value="unit_price">Price</option>
                <option value="quantity">Branch Stock</option>
              </Select>
            </div>

            <div className="flex items-end gap-2">
              <Button
                type="button"
                variant="secondary"
                className="w-full"
                onClick={() => {
                  setSortDesc((d) => !d);
                  setOffset(0);
                }}
              >
                Order: {sortDesc ? "DESC" : "ASC"}
              </Button>
            </div>
          </CardContent>
        </Card>

        {productsQuery.isLoading ? (
          <LoadingState label="Querying products and branch inventory..." />
        ) : productsQuery.error ? (
          <ErrorState title="Could not load products" message={productsQuery.error.message} />
        ) : !data || data.items.length === 0 ? (
          <EmptyState
            title="No products matched your filters"
            description="Try clearing the search box or choosing a different category."
          />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
              <span>
                Showing {offset + 1}–{Math.min(offset + data.items.length, data.total)} of{" "}
                {formatNumber(data.total)} products
              </span>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={data.routing.cache_hit ? "success" : "default"}>
                  {data.routing.cache_hit
                    ? "Cache Hit"
                    : `Shard: ${data.routing.selected_shards.join(", ")}`}
                </Badge>
                <Badge variant="neutral">{formatMs(data.routing.duration_ms)}</Badge>
              </div>
            </div>

            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {data.items.map((item) => (
                <Card key={item.product_id} className="flex flex-col justify-between">
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-slate-400">{item.sku}</span>
                      <Badge variant="neutral">{item.category}</Badge>
                    </div>
                    <CardTitle className="pt-1 text-sm leading-snug text-slate-100">{item.name}</CardTitle>
                    <CardDescription className="text-[11px]">
                      {item.description ?? `${item.category} catalog item`}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3 pt-2">
                    <div className="flex items-center justify-between">
                      <span className="text-base font-semibold text-cyan-300">
                        ${item.unit_price.toFixed(2)}
                      </span>
                      <StockBadge item={item} />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <Button
                        size="sm"
                        disabled={item.stock_status === "out_of_stock"}
                        onClick={() =>
                          addItem({
                            product_id: item.product_id,
                            sku: item.sku,
                            name: item.name,
                            category: item.category,
                            unit_price: item.unit_price,
                          })
                        }
                      >
                        <ShoppingCart className="h-3.5 w-3.5" />
                        Add
                      </Button>
                      <Link href={`/retail/products/${item.product_id}`} className="block">
                        <Button variant="secondary" size="sm" className="w-full">
                          Details
                          <ArrowRight className="h-3.5 w-3.5" />
                        </Button>
                      </Link>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>

            <div className="flex items-center justify-between pt-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
              >
                Previous
              </Button>
              <span className="font-mono text-xs text-slate-400">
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
          </>
        )}
      </RequireRetailAuth>
    </div>
  );
}
