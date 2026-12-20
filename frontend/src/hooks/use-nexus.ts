"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchApi } from "@/lib/api";
import type {
  BenchmarkReportDetail,
  BenchmarkReportSummary,
  HealthResponse,
  HotspotFinding,
  OptimizationRecommendation,
  OverviewResponse,
  QueryExecuteRequest,
  QueryExecuteResponse,
  ShardingPlacementResponse,
  ShardingStatsResponse,
  WorkloadSummary,
} from "@/types/nexus";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => fetchApi<HealthResponse>("/api/health"),
    refetchInterval: 30_000,
  });
}

export function useOverview() {
  return useQuery({
    queryKey: ["overview"],
    queryFn: () => fetchApi<OverviewResponse>("/api/overview"),
  });
}

export function useShardingStats() {
  return useQuery({
    queryKey: ["sharding", "stats"],
    queryFn: () => fetchApi<ShardingStatsResponse>("/api/sharding/stats"),
  });
}

export function useShardingPlacement() {
  return useQuery({
    queryKey: ["sharding", "placement"],
    queryFn: () => fetchApi<ShardingPlacementResponse>("/api/sharding/placement"),
  });
}

export function useExecuteQuery() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: QueryExecuteRequest) =>
      fetchApi<QueryExecuteResponse>("/api/query/execute", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["workload"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useWorkloadSummary() {
  return useQuery({
    queryKey: ["workload", "summary"],
    queryFn: () => fetchApi<WorkloadSummary>("/api/workload/summary"),
  });
}

export function useHotspots() {
  return useQuery({
    queryKey: ["workload", "hotspots"],
    queryFn: () => fetchApi<HotspotFinding[]>("/api/workload/hotspots"),
  });
}

export function useRecommendations() {
  return useQuery({
    queryKey: ["workload", "recommendations"],
    queryFn: () => fetchApi<OptimizationRecommendation[]>("/api/workload/recommendations"),
  });
}

export function useBenchmarks() {
  return useQuery({
    queryKey: ["benchmarks", "list"],
    queryFn: () => fetchApi<BenchmarkReportSummary[]>("/api/benchmarks"),
  });
}

export function useBenchmarkReport(reportId: string | null) {
  return useQuery({
    queryKey: ["benchmarks", "detail", reportId],
    queryFn: () => fetchApi<BenchmarkReportDetail>(`/api/benchmarks/${reportId}`),
    enabled: Boolean(reportId),
  });
}

export function useRunBenchmark() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { warmup_runs: number; iterations: number }) =>
      fetchApi<BenchmarkReportDetail>("/api/benchmarks/run", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["benchmarks"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}
