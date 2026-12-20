"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchApi } from "@/lib/api";
import type {
  BenchmarkReportDetail,
  BenchmarkReportSummary,
  CacheActionResponse,
  CacheConfig,
  CachePolicyName,
  CacheStats,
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
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["workload"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useCacheConfig() {
  return useQuery({
    queryKey: ["cache", "config"],
    queryFn: () => fetchApi<CacheConfig>("/api/cache/config"),
  });
}

export function useCacheStats() {
  return useQuery({
    queryKey: ["cache", "stats"],
    queryFn: () => fetchApi<CacheStats>("/api/cache/stats"),
  });
}

export function useUpdateCachePolicy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: {
      policy?: CachePolicyName;
      enabled?: boolean;
      max_size?: number;
      default_ttl_seconds?: number;
    }) =>
      fetchApi<CacheActionResponse>("/api/cache/policy", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useClearCache() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => fetchApi<CacheActionResponse>("/api/cache/clear", { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cache"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
    },
  });
}

export function useInvalidateCache() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { table_name?: string; key?: string }) =>
      fetchApi<CacheActionResponse>("/api/cache/invalidate", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cache"] });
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
    mutationFn: (payload: { warmup_runs: number; iterations: number; cache_policy: CachePolicyName }) =>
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
