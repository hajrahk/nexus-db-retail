"use client";

import * as React from "react";
import { HardDrive, RefreshCw, Trash2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { ConfirmDialog, ErrorState, LoadingState, MetricCard } from "@/components/ui/state-banner";
import {
  useCacheConfig,
  useCacheStats,
  useClearCache,
  useInvalidateCache,
  useUpdateCachePolicy,
} from "@/hooks/use-nexus";
import { formatMs, formatNumber } from "@/lib/utils";
import type { CachePolicyName } from "@/types/nexus";

export default function CacheManagementPage() {
  const cfgQuery = useCacheConfig();
  const statsQuery = useCacheStats();
  const updatePolicy = useUpdateCachePolicy();
  const clearCache = useClearCache();
  const invalidateTable = useInvalidateCache();

  const [policyOverride, setPolicyOverride] = React.useState<CachePolicyName | null>(null);
  const [enabledOverride, setEnabledOverride] = React.useState<boolean | null>(null);
  const [maxSizeOverride, setMaxSizeOverride] = React.useState<number | null>(null);
  const [ttlOverride, setTtlOverride] = React.useState<number | null>(null);
  const [tableToInvalidate, setTableToInvalidate] = React.useState<string>("orders");
  const [confirmClearOpen, setConfirmClearOpen] = React.useState<boolean>(false);
  const [confirmPolicyOpen, setConfirmPolicyOpen] = React.useState<boolean>(false);

  const policy = policyOverride ?? cfgQuery.data?.policy ?? "adaptive";
  const enabled = enabledOverride ?? cfgQuery.data?.enabled ?? true;
  const maxSize = maxSizeOverride ?? cfgQuery.data?.max_size ?? 1000;
  const ttlSeconds = ttlOverride ?? cfgQuery.data?.default_ttl_seconds ?? 60;

  const isLoading = cfgQuery.isLoading || statsQuery.isLoading;
  const error = cfgQuery.error || statsQuery.error;
  const mutationError = updatePolicy.error || clearCache.error || invalidateTable.error;
  const lastAction = updatePolicy.data || clearCache.data || invalidateTable.data;
  const stats = statsQuery.data;
  const cfg = cfgQuery.data;

  const latencyChartData = stats
    ? [
        { source: "Cache Hit Avg", ms: stats.avg_cache_time_ms },
        { source: "DB Query Avg", ms: stats.avg_db_time_ms },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Cache Management</h1>
        <p className="mt-1 text-xs text-slate-400">
          Configure LRU, LFU, TTL, or Adaptive caching, inspect hit/miss metrics, and invalidate stale entries.
        </p>
      </div>

      {isLoading ? (
        <LoadingState label="Loading cache configuration and statistics..." />
      ) : error ? (
        <ErrorState title="Failed to load cache state" message={error.message} />
      ) : !stats || !cfg ? null : (
        <>
          {mutationError ? (
            <ErrorState title="Cache operation failed" message={mutationError.message} />
          ) : null}
          {lastAction ? (
            <div className="rounded-lg border border-cyan-500/30 bg-cyan-500/10 px-4 py-2 text-xs text-cyan-200">
              Cache updated: policy={lastAction.stats.active_policy}, entries removed={lastAction.removed_entries}, current size={lastAction.stats.current_size}.
            </div>
          ) : null}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Active Policy"
              value={stats.active_policy}
              hint={cfg.enabled ? `Max ${cfg.max_size} · TTL ${cfg.default_ttl_seconds}s` : "Caching Disabled"}
              icon={<HardDrive className="h-4 w-4 text-cyan-400" />}
            />
            <MetricCard
              label="Hit Ratio"
              value={`${(stats.hit_ratio * 100).toFixed(1)}%`}
              hint={`${formatNumber(stats.hits)} hits · ${formatNumber(stats.misses)} misses`}
            />
            <MetricCard
              label="DB Queries Avoided"
              value={formatNumber(stats.db_queries_avoided)}
              hint={`${stats.current_size} entries currently stored`}
            />
            <MetricCard
              label="Evictions / Expirations"
              value={`${stats.evictions} / ${stats.expirations}`}
              hint={`${stats.invalidations} invalidations · ${stats.bypasses} bypasses`}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Policy & Capacity Controls</CardTitle>
                  <Badge variant={cfg.enabled ? "success" : "warning"}>
                    {cfg.enabled ? "Enabled" : "Disabled"}
                  </Badge>
                </div>
                <CardDescription>Updating policy or capacity resets current in-memory entries</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Cache Policy</label>
                    <Select value={policy} onChange={(e) => setPolicyOverride(e.target.value as CachePolicyName)}>
                      <option value="lru">LRU (Least Recently Used)</option>
                      <option value="lfu">LFU (Least Frequently Used)</option>
                      <option value="ttl">TTL (Time To Live)</option>
                      <option value="adaptive">Adaptive (LRU ↔ LFU)</option>
                    </Select>
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Max Entries</label>
                    <Input
                      type="number"
                      min={1}
                      max={50000}
                      value={maxSize}
                      onChange={(e) => setMaxSizeOverride(Math.max(1, Number(e.target.value) || 100))}
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-[11px] text-slate-400">Default TTL (seconds)</label>
                    <Input
                      type="number"
                      min={1}
                      max={86400}
                      value={ttlSeconds}
                      onChange={(e) => setTtlOverride(Math.max(1, Number(e.target.value) || 60))}
                    />
                  </div>
                  <div className="flex items-end pb-2">
                    <label className="flex items-center gap-2 text-slate-200 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={enabled}
                        onChange={(e) => setEnabledOverride(e.target.checked)}
                        className="accent-cyan-500"
                      />
                      Enable Caching
                    </label>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <Button onClick={() => setConfirmPolicyOpen(true)} disabled={updatePolicy.isPending}>
                    <RefreshCw className="h-3.5 w-3.5" />
                    Apply Configuration
                  </Button>
                  <Button
                    variant="danger"
                    onClick={() => setConfirmClearOpen(true)}
                    disabled={clearCache.isPending}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Clear Entire Cache
                  </Button>
                </div>

                <div className="border-t border-slate-800 pt-4">
                  <label className="mb-1.5 block text-[11px] text-slate-400">Table-Level Invalidation</label>
                  <div className="flex gap-2">
                    <Select
                      value={tableToInvalidate}
                      onChange={(e) => setTableToInvalidate(e.target.value)}
                    >
                      <option value="orders">orders</option>
                      <option value="order_items">order_items</option>
                      <option value="inventory">inventory</option>
                      <option value="products">products</option>
                      <option value="branches">branches</option>
                    </Select>
                    <Button
                      variant="secondary"
                      onClick={() => invalidateTable.mutate({ table_name: tableToInvalidate })}
                      disabled={invalidateTable.isPending}
                    >
                      Invalidate Table
                    </Button>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Cache vs Database Response Time</CardTitle>
                <CardDescription>
                  Avg Cache: {formatMs(stats.avg_cache_time_ms)} · Avg DB: {formatMs(stats.avg_db_time_ms)}
                </CardDescription>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={latencyChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="source" stroke="#94A3B8" fontSize={12} />
                    <YAxis stroke="#94A3B8" fontSize={12} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                    />
                    <Bar dataKey="ms" name="Avg Latency (ms)" fill="#00D4FF" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          <ConfirmDialog
            open={confirmClearOpen}
            title="Clear all cached entries?"
            description="This will remove all stored query results from memory. Subsequent queries will hit PostgreSQL until warmed again."
            confirmLabel="Clear Cache"
            onCancel={() => setConfirmClearOpen(false)}
            onConfirm={() => {
              setConfirmClearOpen(false);
              clearCache.mutate();
            }}
          />

          <ConfirmDialog
            open={confirmPolicyOpen}
            title="Apply new cache configuration?"
            description="Applying a new policy, capacity, or TTL replaces the active CacheManager instance and clears existing entries."
            confirmLabel="Apply"
            onCancel={() => setConfirmPolicyOpen(false)}
            onConfirm={() => {
              setConfirmPolicyOpen(false);
              updatePolicy.mutate(
                {
                  policy,
                  enabled,
                  max_size: maxSize,
                  default_ttl_seconds: ttlSeconds,
                },
                {
                  onSuccess: () => {
                    setPolicyOverride(null);
                    setEnabledOverride(null);
                    setMaxSizeOverride(null);
                    setTtlOverride(null);
                  },
                }
              );
            }}
          />
        </>
      )}
    </div>
  );
}
