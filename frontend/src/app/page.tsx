"use client";

import { Activity, Database, HardDrive, Layers, Server } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState, MetricCard } from "@/components/ui/state-banner";
import { useOverview } from "@/hooks/use-nexus";
import { formatMs, formatNumber } from "@/lib/utils";

export default function OverviewPage() {
  const { data, isLoading, error } = useOverview();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">System Overview</h1>
        <p className="mt-1 text-xs text-slate-400">
          Live PostgreSQL & MongoDB health, logical shard status, caching efficiency, and latest benchmark summary.
        </p>
      </div>

      {isLoading ? (
        <LoadingState label="Fetching live system overview..." />
      ) : error ? (
        <ErrorState title="Could not reach FastAPI backend" message={error.message} />
      ) : !data ? (
        <EmptyState title="No overview data" description="Start the FastAPI backend to inspect system metrics." />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Total Source Rows"
              value={
                data.sharding
                  ? formatNumber(Object.values(data.sharding.source).reduce((a, b) => a + b, 0))
                  : "Unavailable"
              }
              hint={data.sharding ? "Across 5 public tables" : "PostgreSQL offline"}
              icon={<Database className="h-4 w-4 text-cyan-400" />}
            />
            <MetricCard
              label="Active Sharding"
              value={data.health.active_strategy ? data.health.active_strategy.toUpperCase() : "Unavailable"}
              hint={data.sharding ? `${Object.keys(data.sharding.shards).length} logical shards` : "No active metadata"}
              icon={<Layers className="h-4 w-4 text-cyan-400" />}
            />
            <MetricCard
              label="Cache Hit Ratio"
              value={`${(data.cache.hit_ratio * 100).toFixed(1)}%`}
              hint={`${data.cache.hits} hits · ${data.cache.misses} misses (${data.cache.active_policy})`}
              icon={<HardDrive className="h-4 w-4 text-emerald-400" />}
            />
            <MetricCard
              label="Observed Queries"
              value={formatNumber(data.workload.total_queries)}
              hint={`${data.hotspots.length} hotspot(s) detected`}
              icon={<Activity className="h-4 w-4 text-amber-400" />}
            />
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Connection & Infrastructure Status</CardTitle>
                <CardDescription>Sanitized service summaries (no credentials exposed)</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <div className="flex items-center gap-2.5">
                    <Server className="h-4 w-4 text-slate-400" />
                    <div>
                      <p className="font-medium text-slate-200">PostgreSQL</p>
                      <p className="text-slate-400">{data.health.postgres_summary}</p>
                    </div>
                  </div>
                  <Badge variant={data.health.postgres_ok ? "success" : "danger"}>
                    {data.health.postgres_ok ? data.health.postgres_message : "Unavailable"}
                  </Badge>
                </div>

                <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#090E17] p-3">
                  <div className="flex items-center gap-2.5">
                    <Server className="h-4 w-4 text-slate-400" />
                    <div>
                      <p className="font-medium text-slate-200">MongoDB Telemetry</p>
                      <p className="text-slate-400">Database: {data.health.mongo_db}</p>
                    </div>
                  </div>
                  <Badge variant={data.health.mongo_ok ? "success" : "warning"}>
                    {data.health.mongo_ok ? "Connected" : data.health.mongo_error ?? "Offline"}
                  </Badge>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Four-Shard Status</CardTitle>
                <CardDescription>Orders and order items distributed across logical schemas</CardDescription>
              </CardHeader>
              <CardContent>
                {!data.sharding ? (
                  <p className="text-xs text-slate-400">Shard counts unavailable while PostgreSQL is disconnected.</p>
                ) : (
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    {Object.entries(data.sharding.shards).map(([shard, counts]) => (
                      <div key={shard} className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-cyan-300">{shard}</span>
                          <Badge variant="neutral">Active</Badge>
                        </div>
                        <div className="mt-2 space-y-0.5 text-slate-400">
                          <div className="flex justify-between">
                            <span>Orders</span>
                            <span className="font-mono text-slate-200">{formatNumber(counts.orders)}</span>
                          </div>
                          <div className="flex justify-between">
                            <span>Order Items</span>
                            <span className="font-mono text-slate-200">{formatNumber(counts.order_items)}</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Retail & Workload Activity</CardTitle>
                <CardDescription>
                  Live read/write operations, cache hits/misses/invalidations, and retail query breakdown
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-2.5">
                    <p className="text-[11px] text-slate-400">Reads</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-cyan-300">
                      {formatNumber(data.workload.access_modes.read ?? 0)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-2.5">
                    <p className="text-[11px] text-slate-400">Writes</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-amber-300">
                      {formatNumber(data.workload.access_modes.write ?? 0)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-2.5">
                    <p className="text-[11px] text-slate-400">Cache Hits / Misses</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-emerald-300">
                      {data.cache.hits} / {data.cache.misses}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-[#090E17] p-2.5">
                    <p className="text-[11px] text-slate-400">Invalidations</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-slate-200">
                      {formatNumber(data.cache.invalidations)}
                    </p>
                  </div>
                </div>

                {Object.keys(data.workload.query_types).length === 0 ? (
                  <p className="text-slate-400">
                    No retail or query activity recorded yet. Browse the Retail catalog, checkout, or run queries in the Query Console.
                  </p>
                ) : (
                  <div className="max-h-48 overflow-auto rounded-lg border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-900/80 text-slate-400">
                        <tr>
                          <th className="px-3 py-2">Operation</th>
                          <th className="px-3 py-2 text-right">Count</th>
                          <th className="px-3 py-2 text-right">DB</th>
                          <th className="px-3 py-2 text-right">Hits</th>
                          <th className="px-3 py-2 text-right">Avg</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {Object.entries(data.workload.query_types).map(([qt, q]) => (
                          <tr key={qt}>
                            <td className="px-3 py-1.5 font-mono text-cyan-300">{qt}</td>
                            <td className="px-3 py-1.5 text-right font-mono text-slate-200">{q.count}</td>
                            <td className="px-3 py-1.5 text-right font-mono text-slate-400">{q.db_count}</td>
                            <td className="px-3 py-1.5 text-right font-mono text-emerald-400">{q.cache_hits}</td>
                            <td className="px-3 py-1.5 text-right font-mono text-slate-300">{formatMs(q.avg_ms)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Popular Products & Branch Traffic</CardTitle>
                <CardDescription>Most frequently accessed products and branches across Retail & Console</CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 text-xs sm:grid-cols-2">
                <div>
                  <p className="mb-2 font-medium text-slate-300">Popular Products</p>
                  {data.workload.top_products.length === 0 ? (
                    <p className="text-slate-500">No product-targeted traffic recorded yet.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {data.workload.top_products.map(([pid, cnt]) => (
                        <div
                          key={pid}
                          className="flex items-center justify-between rounded border border-slate-800 bg-[#090E17] px-2.5 py-1.5 font-mono"
                        >
                          <span className="text-slate-300">product_id={pid}</span>
                          <Badge variant="neutral">{cnt}</Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <p className="mb-2 font-medium text-slate-300">Branch Traffic</p>
                  {data.workload.top_branches.length === 0 ? (
                    <p className="text-slate-500">No branch-scoped traffic recorded yet.</p>
                  ) : (
                    <div className="space-y-1.5">
                      {data.workload.top_branches.map(([bid, cnt]) => (
                        <div
                          key={bid}
                          className="flex items-center justify-between rounded border border-slate-800 bg-[#090E17] px-2.5 py-1.5 font-mono"
                        >
                          <span className="text-slate-300">branch_id={bid}</span>
                          <Badge variant="default">{cnt}</Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Hotspot Summary</CardTitle>
                <CardDescription>Flags only entities meeting minimum observation thresholds</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {data.hotspots.length === 0 ? (
                  <p className="text-slate-400">
                    No hotspots flagged yet. Execute queries in the Query Console to build workload observations.
                  </p>
                ) : (
                  data.hotspots.map((h, idx) => (
                    <div key={`${h.target}-${idx}`} className="rounded-lg border border-amber-500/25 bg-amber-500/5 p-3">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-amber-200">{h.target}</span>
                        <Badge variant="warning">{h.kind}</Badge>
                      </div>
                      <p className="mt-1 text-slate-300">{h.reason}</p>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Latest Benchmark Snapshot</CardTitle>
                <CardDescription>Read from data/benchmarks/ JSON reports</CardDescription>
              </CardHeader>
              <CardContent className="text-xs">
                {!data.latest_benchmark ? (
                  <p className="text-slate-400">No benchmark reports found in data/benchmarks/ yet.</p>
                ) : (
                  <div className="space-y-2">
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="default">Strategy: {data.latest_benchmark.environment.sharding_strategy}</Badge>
                      <Badge variant="neutral">Policy: {data.latest_benchmark.configuration.cache_policy}</Badge>
                      <Badge variant="neutral">Iterations: {data.latest_benchmark.configuration.iterations}</Badge>
                    </div>
                    <div className="mt-2 max-h-48 overflow-auto rounded-lg border border-slate-800">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-900/80 text-slate-400">
                          <tr>
                            <th className="px-3 py-2">Workload</th>
                            <th className="px-3 py-2">Mode</th>
                            <th className="px-3 py-2 text-right">Mean</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80">
                          {data.latest_benchmark.results.slice(0, 8).map((r, i) => (
                            <tr key={`${r.workload_name}-${r.mode}-${i}`}>
                              <td className="px-3 py-1.5 font-mono text-slate-200">{r.workload_name}</td>
                              <td className="px-3 py-1.5 text-slate-400">{r.mode}</td>
                              <td className="px-3 py-1.5 text-right font-mono text-cyan-300">
                                {r.latency ? formatMs(r.latency.mean_ms) : "Failed"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
