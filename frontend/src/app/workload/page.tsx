"use client";

import * as React from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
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
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState, MetricCard } from "@/components/ui/state-banner";
import { useHotspots, useRecommendations, useWorkloadSummary } from "@/hooks/use-nexus";
import { formatMs, formatNumber } from "@/lib/utils";

export default function WorkloadIntelligencePage() {
  const summaryQuery = useWorkloadSummary();
  const hotspotsQuery = useHotspots();
  const recsQuery = useRecommendations();
  const [expandedRec, setExpandedRec] = React.useState<string | null>(null);

  const isLoading = summaryQuery.isLoading || hotspotsQuery.isLoading || recsQuery.isLoading;
  const error = summaryQuery.error || hotspotsQuery.error || recsQuery.error;
  const summary = summaryQuery.data;
  const hotspots = hotspotsQuery.data ?? [];
  const recs = recsQuery.data ?? [];

  const categoryChartData = React.useMemo(() => {
    if (!summary) return [];
    return Object.entries(summary.categories).map(([category, count]) => ({ category, count }));
  }, [summary]);

  const shardChartData = React.useMemo(() => {
    if (!summary) return [];
    return Object.entries(summary.shards).map(([shard, data]) => ({
      shard,
      queries: data.queries,
      total_ms: data.total_ms,
    }));
  }, [summary]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Workload Intelligence</h1>
        <p className="mt-1 text-xs text-slate-400">
          Query classification, per-shard DB load, hotspot detection, and evidence-backed optimization recommendations.
        </p>
      </div>

      {isLoading ? (
        <LoadingState label="Analyzing observed workload..." />
      ) : error ? (
        <ErrorState title="Failed to load workload intelligence" message={error.message} />
      ) : !summary ? null : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Total Observed Queries"
              value={formatNumber(summary.total_queries)}
              hint={`${summary.access_modes.read ?? 0} reads · ${summary.access_modes.write ?? 0} writes`}
            />
            <MetricCard
              label="Cache Hits / DB Misses"
              value={`${summary.cache_hits} / ${summary.cache_misses}`}
              hint={`${summary.failed_queries} failed · ${summary.telemetry_failures} telemetry errs`}
            />
            <MetricCard label="Detected Hotspots" value={String(hotspots.length)} />
            <MetricCard label="Recommendations" value={String(recs.length)} />
          </div>

          {summary.total_queries === 0 ? (
            <EmptyState
              title="No workload activity recorded yet"
              description="Execute queries in the Query Console to observe classification, shard traffic, hotspots, and recommendations."
            />
          ) : (
            <>
              <div className="grid gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle>Query Classification Distribution</CardTitle>
                    <CardDescription>Point lookups, range/search, aggregation, and reference data</CardDescription>
                  </CardHeader>
                  <CardContent className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={categoryChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                        <XAxis dataKey="category" stroke="#94A3B8" fontSize={12} />
                        <YAxis stroke="#94A3B8" fontSize={12} />
                        <Tooltip
                          contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                        />
                        <Bar dataKey="count" fill="#38BDF8" radius={[4, 4, 0, 0]} />
                      </BarChart>
                    </ResponsiveContainer>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Per-Shard DB Traffic</CardTitle>
                    <CardDescription>Excludes cache hits so shard load is never double-counted</CardDescription>
                  </CardHeader>
                  <CardContent className="h-64">
                    {shardChartData.length === 0 ? (
                      <p className="text-xs text-slate-400">No DB shard executions recorded yet.</p>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={shardChartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                          <XAxis dataKey="shard" stroke="#94A3B8" fontSize={12} />
                          <YAxis stroke="#94A3B8" fontSize={12} />
                          <Tooltip
                            contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                          />
                          <Bar dataKey="queries" fill="#22C55E" radius={[4, 4, 0, 0]} />
                        </BarChart>
                      </ResponsiveContainer>
                    )}
                  </CardContent>
                </Card>
              </div>

              <div className="grid gap-4 lg:grid-cols-3">
                <Card className="lg:col-span-2">
                  <CardHeader>
                    <CardTitle>Latency by Query Type</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <div className="overflow-auto rounded-lg border border-slate-800">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-900 text-slate-400">
                          <tr>
                            <th className="px-3 py-2">Query Type</th>
                            <th className="px-3 py-2 text-right">Count</th>
                            <th className="px-3 py-2 text-right">DB</th>
                            <th className="px-3 py-2 text-right">Hits</th>
                            <th className="px-3 py-2 text-right">Avg DB</th>
                            <th className="px-3 py-2 text-right">Max</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80">
                          {Object.entries(summary.query_types).map(([qt, q]) => (
                            <tr key={qt}>
                              <td className="px-3 py-2 font-mono text-cyan-300">{qt}</td>
                              <td className="px-3 py-2 text-right font-mono">{q.count}</td>
                              <td className="px-3 py-2 text-right font-mono">{q.db_count}</td>
                              <td className="px-3 py-2 text-right font-mono">{q.cache_hits}</td>
                              <td className="px-3 py-2 text-right font-mono">{formatMs(q.avg_db_ms)}</td>
                              <td className="px-3 py-2 text-right font-mono">{formatMs(q.max_ms)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Popular Branches & Products</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4 text-xs">
                    <div>
                      <p className="mb-1.5 font-medium text-slate-300">Top Branches</p>
                      {summary.top_branches.length === 0 ? (
                        <p className="text-slate-500">None yet</p>
                      ) : (
                        <div className="space-y-1">
                          {summary.top_branches.map(([bid, cnt]) => (
                            <div key={bid} className="flex justify-between font-mono">
                              <span className="text-slate-300">branch_id={bid}</span>
                              <span className="text-cyan-300">{cnt}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="border-t border-slate-800 pt-3">
                      <p className="mb-1.5 font-medium text-slate-300">Top Products</p>
                      {summary.top_products.length === 0 ? (
                        <p className="text-slate-500">None yet</p>
                      ) : (
                        <div className="space-y-1">
                          {summary.top_products.map(([pid, cnt]) => (
                            <div key={pid} className="flex justify-between font-mono">
                              <span className="text-slate-300">product_id={pid}</span>
                              <span className="text-cyan-300">{cnt}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </CardContent>
                </Card>
              </div>
            </>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Hotspot Findings</CardTitle>
                <CardDescription>Requires at least 10 total observations before flagging</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {hotspots.length === 0 ? (
                  <p className="text-slate-400">No hotspots detected under current thresholds.</p>
                ) : (
                  hotspots.map((h, i) => (
                    <div key={`${h.target}-${i}`} className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-medium text-amber-200">{h.target}</span>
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
                <CardTitle>Optimization Recommendations</CardTitle>
                <CardDescription>Read-only advice backed by quantitative evidence</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {recs.length === 0 ? (
                  <p className="text-slate-400">No recommendations triggered yet.</p>
                ) : (
                  recs.map((r, i) => {
                    const key = `${r.code}-${i}`;
                    const open = expandedRec === key;
                    return (
                      <div key={key} className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-slate-100">{r.title}</span>
                          <Badge variant={r.priority === "high" ? "danger" : "warning"}>{r.priority}</Badge>
                        </div>
                        <p className="mt-1 text-slate-300">{r.action}</p>
                        <button
                          type="button"
                          onClick={() => setExpandedRec(open ? null : key)}
                          className="mt-2 flex items-center gap-1 text-[11px] text-cyan-400 hover:underline cursor-pointer"
                        >
                          {open ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
                          {open ? "Hide Evidence" : "Show Evidence"}
                        </button>
                        {open ? (
                          <pre className="mt-2 overflow-auto rounded bg-slate-950 p-2 font-mono text-[11px] text-slate-300">
                            {JSON.stringify(r.evidence, null, 2)}
                          </pre>
                        ) : null}
                      </div>
                    );
                  })
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
