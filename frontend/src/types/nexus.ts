export type CachePolicyName = "lru" | "lfu" | "ttl" | "adaptive";

export type QueryType =
  | "inventory_lookup"
  | "orders_search"
  | "branch_sales_summary"
  | "product_sales_summary"
  | "reference_products";

export type OrderStatus = "pending" | "paid" | "shipped" | "delivered" | "cancelled";

export interface HealthResponse {
  status: "ok" | "degraded";
  postgres_ok: boolean;
  postgres_summary: string;
  postgres_message: string;
  mongo_ok: boolean;
  mongo_db: string;
  mongo_error: string | null;
  active_strategy: string | null;
}

export interface ShardingStatsResponse {
  active_strategy: string | null;
  source: Record<string, number>;
  shards: Record<string, Record<string, number>>;
}

export interface BranchPlacementItem {
  branch_id: number;
  shard_name: string;
  strategy: string;
}

export interface ShardingPlacementResponse {
  active_strategy: string | null;
  total_branches: number;
  by_shard: Record<string, number[]>;
  placements: BranchPlacementItem[];
}

export interface QueryExecuteRequest {
  query_type: QueryType;
  branch_id?: number | null;
  product_id?: number | null;
  category?: string | null;
  status?: OrderStatus | null;
  low_stock_only?: boolean;
  sort_by?: string | null;
  sort_desc?: boolean;
  limit?: number;
  offset?: number;
  use_cache?: boolean;
}

export interface RoutingExplanation {
  query_type: string;
  intent: string;
  execution_mode: "single_shard" | "scatter_gather";
  routing_strategy: string;
  selected_shards: string[];
  shards_contacted: number;
  reason: string;
  duration_ms: number;
  per_shard_durations_ms: Record<string, number>;
  cache_hit: boolean;
}

export interface QueryExecuteResponse {
  rows: Record<string, unknown>[];
  total_merged_rows: number;
  explanation: RoutingExplanation;
}

export interface CacheConfig {
  enabled: boolean;
  policy: CachePolicyName;
  max_size: number;
  default_ttl_seconds: number;
  adaptive_window: number;
  adaptive_switch_threshold: number;
}

export interface CacheStats {
  active_policy: string;
  hits: number;
  misses: number;
  hit_ratio: number;
  evictions: number;
  expirations: number;
  bypasses: number;
  invalidations: number;
  current_size: number;
  db_queries_avoided: number;
  avg_cache_time_ms: number;
  avg_db_time_ms: number;
}

export interface CacheActionResponse {
  removed_entries: number;
  config: CacheConfig;
  stats: CacheStats;
}

export interface WorkloadSummary {
  total_queries: number;
  cache_hits: number;
  cache_misses: number;
  failed_queries: number;
  categories: Record<string, number>;
  access_modes: Record<string, number>;
  query_types: Record<
    string,
    {
      count: number;
      db_count: number;
      cache_hits: number;
      avg_ms: number;
      avg_db_ms: number;
      max_ms: number;
    }
  >;
  shards: Record<string, { queries: number; total_ms: number }>;
  top_branches: [number, number][];
  top_products: [number, number][];
  telemetry_failures: number;
}

export interface HotspotFinding {
  kind: string;
  target: string;
  metric_value: number;
  threshold: number;
  observations: number;
  reason: string;
}

export interface OptimizationRecommendation {
  code: string;
  priority: "high" | "medium" | "low";
  title: string;
  action: string;
  evidence: Record<string, unknown>;
}

export interface BenchmarkReportSummary {
  report_id: string;
  generated_at: string;
  sharding_strategy: string;
  cache_policy: string;
  iterations: number;
  warmup_runs: number;
  all_equivalent: boolean;
}

export interface BenchmarkModeResult {
  mode: "baseline" | "sharded" | "optimized_cold" | "optimized_warm";
  workload_name: string;
  warmup_runs: number;
  iterations: number;
  success_count: number;
  failure_count: number;
  errors: string[];
  latency: {
    samples: number;
    mean_ms: number;
    median_ms: number;
    min_ms: number;
    max_ms: number;
    p95_ms: number;
    p99_ms: number;
    total_ms: number;
    throughput_qps: number;
  } | null;
  shard_queries_executed: number;
  db_queries_executed: number;
  cache_hits: number;
  cache_misses: number;
  cache_hit_ratio: number;
}

export interface BenchmarkReportDetail {
  report_id?: string;
  generated_at: string;
  environment: {
    python: string;
    platform: string;
    postgres: string;
    sharding_strategy: string;
  };
  configuration: {
    warmup_runs: number;
    iterations: number;
    cache_policy: CachePolicyName;
    cache_max_size: number;
    cache_ttl_seconds: number;
    source_schema: string;
  };
  scenarios: { name: string; description: string }[];
  results: BenchmarkModeResult[];
  equivalence_checks: {
    workload_name: string;
    baseline_row_count: number;
    sharded_matches_baseline: boolean;
    optimized_matches_baseline: boolean;
    details: string;
  }[];
  warnings: string[];
}

export interface OverviewResponse {
  health: HealthResponse;
  sharding: ShardingStatsResponse | null;
  cache: CacheStats;
  workload: WorkloadSummary;
  hotspots: HotspotFinding[];
  latest_benchmark: BenchmarkReportDetail | null;
}
