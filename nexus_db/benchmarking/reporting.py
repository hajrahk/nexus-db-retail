"""JSON and console reporting for benchmark runs."""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from nexus_db.benchmarking.models import (
    BenchmarkConfig,
    EquivalenceCheck,
    ModeResult,
    WorkloadSpec,
)


def build_report_dict(
    cfg: BenchmarkConfig,
    workloads: list[WorkloadSpec],
    results: list[ModeResult],
    equivalence: list[EquivalenceCheck],
    *,
    postgres_version: str = "unknown",
    sharding_strategy: str = "unknown",
) -> dict[str, Any]:
    """Assemble a machine-readable benchmark report."""
    warnings: list[str] = [
        "Logical shards (shard_1..shard_4) run on one PostgreSQL server and share CPU, RAM, and disk I/O.",
    ]
    if cfg.iterations < 10:
        warnings.append(
            f"Low sample count (iterations={cfg.iterations}); increase iterations for higher statistical stability."
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "postgres": postgres_version,
            "sharding_strategy": sharding_strategy,
        },
        "configuration": {
            "warmup_runs": cfg.warmup_runs,
            "iterations": cfg.iterations,
            "cache_policy": cfg.cache_policy,
            "cache_max_size": cfg.cache_max_size,
            "cache_ttl_seconds": cfg.cache_ttl_seconds,
            "source_schema": cfg.source_schema,
        },
        "scenarios": [{"name": w.name, "description": w.description} for w in workloads],
        "results": [r.to_dict() for r in results],
        "equivalence_checks": [e.to_dict() for e in equivalence],
        "warnings": warnings,
    }


def save_json_report(report: dict[str, Any], output_dir: Path) -> Path:
    """Write the report dictionary as formatted JSON into `output_dir`."""
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = output_dir / f"benchmark_{stamp}.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return path


def format_console_summary(report: dict[str, Any]) -> str:
    """Format a readable console table from a benchmark report."""
    lines: list[str] = []
    env = report["environment"]
    cfg = report["configuration"]
    lines.append(
        f"Environment: Python {env['python']} | {env['postgres']} | Strategy: {env['sharding_strategy']}"
    )
    lines.append(
        f"Config: warmup={cfg['warmup_runs']}, iterations={cfg['iterations']}, "
        f"cache_policy={cfg['cache_policy']} (max={cfg['cache_max_size']})"
    )

    header = (
        f"\n{'Workload':<24} | {'Mode':<15} | {'N':>3} | {'Mean(ms)':>9} | {'Med(ms)':>8} | "
        f"{'p95(ms)':>8} | {'p99(ms)':>8} | {'QPS':>9} | {'Hit%':>6} | {'Shards':>6}"
    )
    lines.append(header)
    lines.append("-" * len(header))

    for r in report["results"]:
        lat = r["latency"]
        if lat:
            lines.append(
                f"{r['workload_name']:<24} | {r['mode']:<15} | {lat['samples']:>3} | "
                f"{lat['mean_ms']:>9.2f} | {lat['median_ms']:>8.2f} | "
                f"{lat['p95_ms']:>8.2f} | {lat['p99_ms']:>8.2f} | "
                f"{lat['throughput_qps']:>9.1f} | {r['cache_hit_ratio']*100:>5.1f}% | "
                f"{r['shard_queries_executed']:>6}"
            )
        else:
            lines.append(
                f"{r['workload_name']:<24} | {r['mode']:<15} |   0 | FAILED ({r['failure_count']} errors)"
            )

    lines.append("\nEquivalence checks:")
    for eq in report["equivalence_checks"]:
        lines.append(
            f"  {eq['workload_name']:<24}: rows={eq['baseline_row_count']:<3} "
            f"sharded_ok={eq['sharded_matches_baseline']} optimized_ok={eq['optimized_matches_baseline']}"
        )

    lines.append("\nWarnings & limitations:")
    for w in report["warnings"]:
        lines.append(f"  - {w}")
    return "\n".join(lines)
