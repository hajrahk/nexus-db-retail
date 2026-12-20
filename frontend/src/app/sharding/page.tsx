"use client";

import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { useShardingPlacement, useShardingStats, useWorkloadSummary } from "@/hooks/use-nexus";
import { formatNumber } from "@/lib/utils";

export default function ShardingExplorerPage() {
  const stats = useShardingStats();
  const placement = useShardingPlacement();
  const workload = useWorkloadSummary();
  const [selectedShard, setSelectedShard] = React.useState<string>("all");

  const isLoading = stats.isLoading || placement.isLoading;
  const error = stats.error || placement.error;

  const rowChartData = React.useMemo(() => {
    if (!stats.data) return [];
    return Object.entries(stats.data.shards).map(([shard, counts]) => ({
      shard,
      inventory: counts.inventory ?? 0,
      orders: counts.orders ?? 0,
      order_items: counts.order_items ?? 0,
    }));
  }, [stats.data]);

  const trafficChartData = React.useMemo(() => {
    if (!stats.data) return [];
    const shardTraffic = workload.data?.shards ?? {};
    return Object.keys(stats.data.shards).map((shard) => ({
      shard,
      queries: shardTraffic[shard]?.queries ?? 0,
      total_ms: shardTraffic[shard]?.total_ms ?? 0,
    }));
  }, [stats.data, workload.data]);

  const filteredPlacements = React.useMemo(() => {
    if (!placement.data) return [];
    if (selectedShard === "all") return placement.data.placements;
    return placement.data.placements.filter((p) => p.shard_name === selectedShard);
  }, [placement.data, selectedShard]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-100">Sharding Explorer</h1>
          <p className="mt-1 text-xs text-slate-400">
            Inspect logical PostgreSQL shard schemas, branch-to-shard placement, row counts, and live shard traffic.
          </p>
        </div>
        {stats.data?.active_strategy ? (
          <Badge variant="default">Active Strategy: {stats.data.active_strategy.toUpperCase()}</Badge>
        ) : null}
      </div>

      {isLoading ? (
        <LoadingState label="Loading shard distribution and placement metadata..." />
      ) : error ? (
        <ErrorState title="Sharding metadata unavailable" message={error.message} />
      ) : !stats.data || !placement.data ? (
        <EmptyState title="No sharding data" description="Run scripts.shard_data to initialize logical shards." />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(stats.data.shards).map(([shard, counts]) => {
              const branches = placement.data.by_shard[shard] ?? [];
              return (
                <Card key={shard}>
                  <CardHeader className="pb-2">
                    <div className="flex items-center justify-between">
                      <CardTitle className="text-cyan-300">{shard}</CardTitle>
                      <Badge variant="neutral">{branches.length} branches</Badge>
                    </div>
                    <CardDescription className="truncate font-mono text-[11px]">
                      IDs: {branches.slice(0, 6).join(", ")}
                      {branches.length > 6 ? "…" : ""}
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-1 text-xs text-slate-300">
                    <div className="flex justify-between">
                      <span className="text-slate-400">Inventory</span>
                      <span className="font-mono">{formatNumber(counts.inventory)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Orders</span>
                      <span className="font-mono">{formatNumber(counts.orders)}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-slate-400">Order Items</span>
                      <span className="font-mono">{formatNumber(counts.order_items)}</span>
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Per-Shard Row Distribution</CardTitle>
                <CardDescription>Sharded tables partitioned by branch_id</CardDescription>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={rowChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="shard" stroke="#94A3B8" fontSize={12} />
                    <YAxis stroke="#94A3B8" fontSize={12} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="inventory" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="orders" fill="#22C55E" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="order_items" fill="#F59E0B" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Per-Shard Workload Traffic</CardTitle>
                <CardDescription>Observed DB queries routed per shard (excludes cache hits)</CardDescription>
              </CardHeader>
              <CardContent className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={trafficChartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                    <XAxis dataKey="shard" stroke="#94A3B8" fontSize={12} />
                    <YAxis stroke="#94A3B8" fontSize={12} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="queries" name="DB Queries" fill="#00D4FF" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-4">
              <div>
                <CardTitle>Branch-to-Shard Placement ({placement.data.total_branches} branches)</CardTitle>
                <CardDescription>Read directly from nexus_meta.branch_placement</CardDescription>
              </div>
              <div className="w-44">
                <Select value={selectedShard} onChange={(e) => setSelectedShard(e.target.value)}>
                  <option value="all">All Shards</option>
                  {Object.keys(stats.data.shards).map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
            </CardHeader>
            <CardContent>
              <div className="max-h-72 overflow-auto rounded-lg border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-900 text-slate-400">
                    <tr>
                      <th className="px-4 py-2">Branch ID</th>
                      <th className="px-4 py-2">Assigned Shard</th>
                      <th className="px-4 py-2">Strategy</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {filteredPlacements.map((p) => (
                      <tr key={p.branch_id} className="hover:bg-slate-900/40">
                        <td className="px-4 py-2 font-mono text-slate-200">{p.branch_id}</td>
                        <td className="px-4 py-2 font-mono text-cyan-300">{p.shard_name}</td>
                        <td className="px-4 py-2 text-slate-400">{p.strategy}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
