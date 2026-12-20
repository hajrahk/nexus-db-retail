"""Run NEXUS DB benchmarks and save a JSON report.

Usage:
    .venv\\Scripts\\python.exe -m scripts.run_benchmarks --warmup 2 --iterations 5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from nexus_db.benchmarking import (
    BenchmarkConfig,
    BenchmarkRunner,
    build_report_dict,
    default_workloads,
    format_console_summary,
    save_json_report,
)
from nexus_db.database import check_connection, get_connection
from nexus_db.sharding.config import ShardConfig
from nexus_db.sharding.metadata import load_active_placement_map


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NEXUS DB performance benchmarks.")
    parser.add_argument("--warmup", type=int, default=2, help="warm-up runs per scenario")
    parser.add_argument("--iterations", type=int, default=5, help="measured iterations per scenario")
    parser.add_argument(
        "--cache-policy",
        choices=("lru", "lfu", "ttl", "adaptive"),
        default="adaptive",
        help="cache policy for optimized modes",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("data/benchmarks"), help="JSON output directory")
    args = parser.parse_args()

    ok, msg = check_connection()
    if not ok:
        print(f"ERROR: PostgreSQL connection failed: {msg}")
        return 1

    pg_version = msg.split(",")[0]
    shard_cfg = ShardConfig()
    with get_connection() as conn:
        strategy_name, _ = load_active_placement_map(conn, shard_cfg)

    cfg = BenchmarkConfig(
        warmup_runs=args.warmup,
        iterations=args.iterations,
        cache_policy=args.cache_policy,
        output_dir=args.output_dir,
    )
    workloads = default_workloads()
    runner = BenchmarkRunner(cfg=cfg, shard_cfg=shard_cfg)
    results, checks = runner.run(workloads=workloads)

    report = build_report_dict(
        cfg,
        workloads,
        results,
        checks,
        postgres_version=pg_version,
        sharding_strategy=strategy_name,
    )
    out_path = save_json_report(report, cfg.output_dir)
    print(format_console_summary(report))
    print(f"\nSaved JSON report: {out_path}")

    all_eq = all(c.sharded_matches_baseline and c.optimized_matches_baseline for c in checks)
    any_fail = any(r.failure_count > 0 for r in results)
    return 0 if (all_eq and not any_fail) else 1


if __name__ == "__main__":
    sys.exit(main())
