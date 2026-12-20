"use client";

import * as React from "react";
import { ChevronDown, ChevronRight, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState } from "@/components/ui/state-banner";
import { useExecuteQuery } from "@/hooks/use-nexus";
import { formatMs } from "@/lib/utils";
import type { OrderStatus, QueryExecuteRequest, QueryType } from "@/types/nexus";

const SORT_OPTIONS: Record<QueryType, string[]> = {
  inventory_lookup: ["quantity", "updated_at", "product_id", "branch_id"],
  orders_search: ["order_date", "total_amount", "order_id"],
  branch_sales_summary: ["total_revenue", "order_count", "branch_id"],
  product_sales_summary: ["total_revenue", "units_sold", "product_id"],
  reference_products: ["product_id", "unit_price", "name"],
};

export default function QueryConsolePage() {
  const mutation = useExecuteQuery();
  const [queryType, setQueryType] = React.useState<QueryType>("inventory_lookup");
  const [branchId, setBranchId] = React.useState<string>("14");
  const [productId, setProductId] = React.useState<string>("");
  const [category, setCategory] = React.useState<string>("");
  const [status, setStatus] = React.useState<string>("");
  const [lowStockOnly, setLowStockOnly] = React.useState<boolean>(false);
  const [sortBy, setSortBy] = React.useState<string>("quantity");
  const [sortDesc, setSortDesc] = React.useState<boolean>(true);
  const [limit, setLimit] = React.useState<number>(10);
  const [offset, setOffset] = React.useState<number>(0);
  const [useCache, setUseCache] = React.useState<boolean>(true);
  const [showDetails, setShowDetails] = React.useState<boolean>(true);

  const handleQueryTypeChange = (next: QueryType) => {
    setQueryType(next);
    setSortBy(SORT_OPTIONS[next][0]);
    setOffset(0);
  };

  const runQuery = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const payload: QueryExecuteRequest = {
      query_type: queryType,
      branch_id: branchId.trim() ? Number(branchId) : null,
      product_id: productId.trim() ? Number(productId) : null,
      category: category.trim() || null,
      status: status ? (status as OrderStatus) : null,
      low_stock_only: lowStockOnly,
      sort_by: sortBy,
      sort_desc: sortDesc,
      limit,
      offset,
      use_cache: useCache,
    };
    mutation.mutate(payload);
  };

  const result = mutation.data;
  const columns = result && result.rows.length > 0 ? Object.keys(result.rows[0]) : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Query Console</h1>
        <p className="mt-1 text-xs text-slate-400">
          Execute validated, parameterized queries through QueryRouter with live routing explanations and caching.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Structured Query Builder</CardTitle>
          <CardDescription>Only validated query types and allowlisted filters are permitted</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={runQuery} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Query Type</label>
              <Select
                value={queryType}
                onChange={(e) => handleQueryTypeChange(e.target.value as QueryType)}
              >
                <option value="inventory_lookup">inventory_lookup</option>
                <option value="orders_search">orders_search</option>
                <option value="branch_sales_summary">branch_sales_summary</option>
                <option value="product_sales_summary">product_sales_summary</option>
                <option value="reference_products">reference_products</option>
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Branch ID (blank = scatter-gather)</label>
              <Input
                type="number"
                min={1}
                placeholder="e.g. 14"
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
              />
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Product ID (optional)</label>
              <Input
                type="number"
                min={1}
                placeholder="e.g. 677"
                value={productId}
                onChange={(e) => setProductId(e.target.value)}
              />
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Category (optional)</label>
              <Input
                placeholder="e.g. Electronics"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              />
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Order Status (optional)</label>
              <Select value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="">Any status</option>
                <option value="pending">pending</option>
                <option value="paid">paid</option>
                <option value="shipped">shipped</option>
                <option value="delivered">delivered</option>
                <option value="cancelled">cancelled</option>
              </Select>
            </div>

            <div>
              <label className="mb-1 block text-[11px] text-slate-400">Sort By</label>
              <Select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
                {SORT_OPTIONS[queryType].map((col) => (
                  <option key={col} value={col}>
                    {col}
                  </option>
                ))}
              </Select>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Limit</label>
                <Input
                  type="number"
                  min={1}
                  max={200}
                  value={limit}
                  onChange={(e) => setLimit(Math.max(1, Number(e.target.value) || 10))}
                />
              </div>
              <div>
                <label className="mb-1 block text-[11px] text-slate-400">Offset</label>
                <Input
                  type="number"
                  min={0}
                  value={offset}
                  onChange={(e) => setOffset(Math.max(0, Number(e.target.value) || 0))}
                />
              </div>
            </div>

            <div className="flex flex-col justify-end gap-2">
              <div className="flex items-center gap-4 text-xs text-slate-300">
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={sortDesc}
                    onChange={(e) => setSortDesc(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  DESC
                </label>
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={lowStockOnly}
                    onChange={(e) => setLowStockOnly(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Low Stock
                </label>
                <label className="flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={useCache}
                    onChange={(e) => setUseCache(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Use Cache
                </label>
              </div>
              <Button type="submit" disabled={mutation.isPending}>
                <Play className="h-3.5 w-3.5" />
                {mutation.isPending ? "Executing..." : "Execute Query"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {mutation.error ? (
        <ErrorState title="Query Execution Failed" message={mutation.error.message} />
      ) : null}

      {result ? (
        <>
          <Card>
            <CardHeader className="pb-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <CardTitle>Routing Explanation</CardTitle>
                  <Badge variant={result.explanation.cache_hit ? "success" : "default"}>
                    {result.explanation.cache_hit ? "Cache Hit" : "Cache Miss (DB)"}
                  </Badge>
                  <Badge variant="neutral">{result.explanation.execution_mode}</Badge>
                </div>
                <button
                  type="button"
                  onClick={() => setShowDetails((v) => !v)}
                  className="flex items-center gap-1 text-xs text-slate-400 hover:text-slate-200 cursor-pointer"
                >
                  {showDetails ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                  Technical Details
                </button>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Latency</p>
                  <p className="mt-1 font-mono text-base font-semibold text-cyan-300">
                    {formatMs(result.explanation.duration_ms)}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Shards Contacted</p>
                  <p className="mt-1 font-mono text-base font-semibold text-slate-100">
                    {result.explanation.shards_contacted}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Routing Strategy</p>
                  <p className="mt-1 font-mono text-base font-semibold text-slate-100">
                    {result.explanation.routing_strategy}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <p className="text-slate-400">Merged Pool Rows</p>
                  <p className="mt-1 font-mono text-base font-semibold text-slate-100">
                    {result.total_merged_rows}
                  </p>
                </div>
              </div>

              {showDetails ? (
                <div className="rounded-lg border border-slate-800 bg-[#090E17] p-3 space-y-1.5 text-slate-300">
                  <p>
                    <span className="text-slate-400">Intent:</span> {result.explanation.intent}
                  </p>
                  <p>
                    <span className="text-slate-400">Reason:</span> {result.explanation.reason}
                  </p>
                  <p>
                    <span className="text-slate-400">Selected Shards:</span>{" "}
                    <span className="font-mono text-cyan-300">
                      {result.explanation.selected_shards.join(", ") || "None (served from cache)"}
                    </span>
                  </p>
                  {Object.keys(result.explanation.per_shard_durations_ms).length > 0 ? (
                    <p>
                      <span className="text-slate-400">Per-Shard Timings:</span>{" "}
                      <span className="font-mono">
                        {Object.entries(result.explanation.per_shard_durations_ms)
                          .map(([s, ms]) => `${s}: ${ms} ms`)
                          .join(" | ")}
                      </span>
                    </p>
                  ) : null}
                </div>
              ) : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <CardTitle>Query Results ({result.rows.length} rows shown)</CardTitle>
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={offset === 0 || mutation.isPending}
                  onClick={() => {
                    const nextOffset = Math.max(0, offset - limit);
                    setOffset(nextOffset);
                    mutation.mutate({
                      query_type: queryType,
                      branch_id: branchId.trim() ? Number(branchId) : null,
                      product_id: productId.trim() ? Number(productId) : null,
                      category: category.trim() || null,
                      status: status ? (status as OrderStatus) : null,
                      low_stock_only: lowStockOnly,
                      sort_by: sortBy,
                      sort_desc: sortDesc,
                      limit,
                      offset: nextOffset,
                      use_cache: useCache,
                    });
                  }}
                >
                  Prev
                </Button>
                <span className="font-mono text-xs text-slate-400">offset={offset}</span>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  disabled={result.rows.length < limit || mutation.isPending}
                  onClick={() => {
                    const nextOffset = offset + limit;
                    setOffset(nextOffset);
                    mutation.mutate({
                      query_type: queryType,
                      branch_id: branchId.trim() ? Number(branchId) : null,
                      product_id: productId.trim() ? Number(productId) : null,
                      category: category.trim() || null,
                      status: status ? (status as OrderStatus) : null,
                      low_stock_only: lowStockOnly,
                      sort_by: sortBy,
                      sort_desc: sortDesc,
                      limit,
                      offset: nextOffset,
                      use_cache: useCache,
                    });
                  }}
                >
                  Next
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              {result.rows.length === 0 ? (
                <EmptyState title="No matching rows" description="Try widening your filters or changing branch_id." />
              ) : (
                <div className="max-h-96 overflow-auto rounded-lg border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-slate-900 text-slate-400">
                      <tr>
                        {columns.map((col) => (
                          <th key={col} className="whitespace-nowrap px-3 py-2">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80">
                      {result.rows.map((row, idx) => (
                        <tr key={idx} className="hover:bg-slate-900/40">
                          {columns.map((col) => (
                            <td key={col} className="whitespace-nowrap px-3 py-1.5 font-mono text-slate-200">
                              {String(row[col] ?? "—")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
