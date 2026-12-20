"""Latency percentile and throughput calculations."""

from __future__ import annotations

import statistics

import numpy as np

from nexus_db.benchmarking.models import LatencyStats


def compute_latency_stats(latencies_ms: list[float]) -> LatencyStats:
    """Compute mean, median, min, max, p95, p99, and QPS from millisecond samples."""
    if not latencies_ms:
        raise ValueError("Cannot compute latency statistics from an empty sample list.")

    arr = np.asarray(latencies_ms, dtype=float)
    total_ms = float(arr.sum())
    samples = len(latencies_ms)
    qps = round(samples / (total_ms / 1000.0), 2) if total_ms > 0 else 0.0

    return LatencyStats(
        samples=samples,
        mean_ms=round(float(statistics.mean(latencies_ms)), 3),
        median_ms=round(float(statistics.median(latencies_ms)), 3),
        min_ms=round(float(arr.min()), 3),
        max_ms=round(float(arr.max()), 3),
        p95_ms=round(float(np.percentile(arr, 95)), 3),
        p99_ms=round(float(np.percentile(arr, 99)), 3),
        total_ms=round(total_ms, 3),
        throughput_qps=qps,
    )
