"use client";

import * as React from "react";
import { Play } from "lucide-react";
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
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form-controls";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/state-banner";
import { useBenchmarkReport, useBenchmarks, useRunBenchmark } from "@/hooks/use-nexus";
import { formatMs } from "@/lib/utils";
import type { CachePolicyName } from "@/types/nexus";

export default function BenchmarkAnalyticsPage() {
  const listQuery = useBenchmarks();
  const runMutation = useRunBenchmark();

  const [selectedId, setSelectedId] = React.useState<string | null>(null);
  const [warmup, setWarmup] = React.useState<number>(1);
  const [iterations, setIterations] = React.useState<number>(3);
  const [cachePolicy, setCachePolicy] = React.useState<CachePolicyName>("adaptive");

  const activeReportId = selectedId ?? listQuery.data?.[0]?.report_id ?? null;
  const detailQuery = useBenchmarkReport(activeReportId);
  const report = detailQuery.data;

  const handleRun = () => {
    runMutation.mutate(
      { warmup_runs: warmup, iterations, cache_policy: cachePolicy },
      {
        onSuccess: (created) => {
          if (created.report_id) setSelectedId(created.report_id);
        },
      }
    );
  };

  const latencyComparison = React.useMemo(() => {
    if (!report) return [];
    const byWorkload: Record<string, Record<string, number>> = {};
    for (const r of report.results) {
      if (!r.latency) continue;
      byWorkload[r.workload_name] ??= {};
      byWorkload[r.workload_name][r.mode] = r.latency.mean_ms;
    }
    return Object.entries(byWorkload).map(([workload, modes]) => ({
      workload,
      baseline: modes.baseline ?? 0,
      sharded: modes.sharded ?? 0,
      optimized_cold: modes.optimized_cold ?? 0,
      optimized_warm: modes.optimized_warm ?? 0,
    }));
  }, [report]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-slate-100">Benchmark Analytics</h1>
        <p className="mt-1 text-xs text-slate-400">
          Compare Baseline (public), Sharded (no cache), Optimized Cold, and Optimized Warm performance from JSON reports.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Report Selector & Explicit Benchmark Runner</CardTitle>
          <CardDescription>
            Benchmarks never run automatically on page load. Conservative defaults keep local runs fast.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div className="lg:col-span-2">
            <label className="mb-1 block text-[11px] text-slate-400">Saved Benchmark Report</label>
            <Select
              value={activeReportId ?? ""}
              onChange={(e) => setSelectedId(e.target.value || null)}
              disabled={!listQuery.data || listQuery.data.length === 0}
            >
              {!listQuery.data || listQuery.data.length === 0 ? (
                <option value="">No reports in data/benchmarks/</option>
              ) : (
                listQuery.data.map((item) => (
                  <option key={item.report_id} value={item.report_id}>
                    {item.report_id} ({item.sharding_strategy}, N={item.iterations})
                  </option>
                ))
              )}
            </Select>
          </div>

          <div>
            <label className="mb-1 block text-[11px] text-slate-400">Warm-up Runs</label>
            <Input
              type="number"
              min={0}
              max={10}
              value={warmup}
              onChange={(e) => setWarmup(Math.max(0, Number(e.target.value) || 0))}
            />
          </div>

          <div>
            <label className="mb-1 block text-[11px] text-slate-400">Iterations</label>
            <Input
              type="number"
              min={1}
              max={25}
              value={iterations}
              onChange={(e) => setIterations(Math.max(1, Number(e.target.value) || 3))}
            />
          </div>

          <div className="flex flex-col justify-end gap-2">
            <Select value={cachePolicy} onChange={(e) => setCachePolicy(e.target.value as CachePolicyName)}>
              <option value="adaptive">adaptive</option>
              <option value="lru">lru</option>
              <option value="lfu">lfu</option>
              <option value="ttl">ttl</option>
            </Select>
            <Button onClick={handleRun} disabled={runMutation.isPending}>
              <Play className="h-3.5 w-3.5" />
              {runMutation.isPending ? "Running..." : "Run Benchmark"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {runMutation.error ? (
        <ErrorState title="Benchmark Run Failed" message={runMutation.error.message} />
      ) : null}

      {listQuery.isLoading || detailQuery.isLoading ? (
        <LoadingState label="Loading benchmark report..." />
      ) : listQuery.error ? (
        <ErrorState title="Could not list benchmark reports" message={listQuery.error.message} />
      ) : !report ? (
        <EmptyState
          title="No benchmark report selected"
          description="Click 'Run Benchmark' above or run scripts.run_benchmarks from the CLI."
        />
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            <Badge variant="default">Strategy: {report.environment.sharding_strategy}</Badge>
            <Badge variant="neutral">Policy: {report.configuration.cache_policy}</Badge>
            <Badge variant="neutral">Warm-up: {report.configuration.warmup_runs}</Badge>
            <Badge variant="neutral">Iterations: {report.configuration.iterations}</Badge>
            <Badge variant="neutral">{report.environment.postgres}</Badge>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Mean Latency Comparison (ms)</CardTitle>
              <CardDescription>Lower is faster; note cold-cache vs warm-cache separation</CardDescription>
            </CardHeader>
            <CardContent className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={latencyComparison}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="workload" stroke="#94A3B8" fontSize={11} />
                  <YAxis stroke="#94A3B8" fontSize={12} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0F1724", borderColor: "#334155", fontSize: 12 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="baseline" fill="#94A3B8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="sharded" fill="#F59E0B" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="optimized_cold" fill="#38BDF8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="optimized_warm" fill="#22C55E" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Detailed Latency, Throughput & Cache Metrics</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="overflow-auto rounded-lg border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-900 text-slate-400">
                    <tr>
                      <th className="px-3 py-2">Workload</th>
                      <th className="px-3 py-2">Mode</th>
                      <th className="px-3 py-2 text-right">N</th>
                      <th className="px-3 py-2 text-right">Mean</th>
                      <th className="px-3 py-2 text-right">Median</th>
                      <th className="px-3 py-2 text-right">p95</th>
                      <th className="px-3 py-2 text-right">p99</th>
                      <th className="px-3 py-2 text-right">QPS</th>
                      <th className="px-3 py-2 text-right">Hit %</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/80">
                    {report.results.map((r, idx) => (
                      <tr key={`${r.workload_name}-${r.mode}-${idx}`} className="hover:bg-slate-900/40">
                        <td className="px-3 py-1.5 font-mono text-slate-200">{r.workload_name}</td>
                        <td className="px-3 py-1.5 text-slate-300">{r.mode}</td>
                        <td className="px-3 py-1.5 text-right font-mono">{r.latency?.samples ?? 0}</td>
                        <td className="px-3 py-1.5 text-right font-mono text-cyan-300">
                          {formatMs(r.latency?.mean_ms)}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono">{formatMs(r.latency?.median_ms)}</td>
                        <td className="px-3 py-1.5 text-right font-mono">{formatMs(r.latency?.p95_ms)}</td>
                        <td className="px-3 py-1.5 text-right font-mono">{formatMs(r.latency?.p99_ms)}</td>
                        <td className="px-3 py-1.5 text-right font-mono">
                          {r.latency ? r.latency.throughput_qps.toFixed(1) : "—"}
                        </td>
                        <td className="px-3 py-1.5 text-right font-mono">
                          {(r.cache_hit_ratio * 100).toFixed(1)}%
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Correctness & Result Equivalence</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {report.equivalence_checks.map((eq) => (
                  <div
                    key={eq.workload_name}
                    className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#090E17] p-3"
                  >
                    <div>
                      <p className="font-mono text-slate-200">{eq.workload_name}</p>
                      <p className="text-slate-400">Baseline rows: {eq.baseline_row_count}</p>
                    </div>
                    <Badge
                      variant={eq.sharded_matches_baseline && eq.optimized_matches_baseline ? "success" : "danger"}
                    >
                      {eq.sharded_matches_baseline && eq.optimized_matches_baseline ? "Exact Match" : "Mismatch"}
                    </Badge>
                  </div>
                ))}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Warnings & Limitations</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-slate-300">
                {report.warnings.map((w, i) => (
                  <p key={i} className="rounded-lg border border-slate-800 bg-[#090E17] p-3">
                    {w}
                  </p>
                ))}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
