"""Configurable hotspot detection with minimum-observation safeguards."""

from __future__ import annotations

from dataclasses import dataclass

from nexus_db.optimizer.models import HotspotFinding
from nexus_db.optimizer.monitor import WorkloadMonitor


@dataclass(frozen=True)
class HotspotConfig:
    """Thresholds required before flagging any hotspot."""

    min_total_observations: int = 10
    min_entity_observations: int = 4
    entity_share_threshold: float = 0.35
    shard_skew_ratio: float = 1.6
    slow_query_avg_ms: float = 500.0


class HotspotDetector:
    """Detects skewed branches, hot products, overloaded shards, and slow query types."""

    def __init__(self, config: HotspotConfig | None = None) -> None:
        self.config = config or HotspotConfig()

    def detect(self, monitor: WorkloadMonitor) -> list[HotspotFinding]:
        summary = monitor.get_summary()
        total_obs = summary["total_queries"]
        if total_obs < self.config.min_total_observations:
            return []

        findings: list[HotspotFinding] = []

        # 1. Hot products
        total_prod_refs = sum(monitor.product_counts.values())
        if total_prod_refs >= self.config.min_entity_observations:
            for pid, count in monitor.product_counts.items():
                share = count / total_prod_refs
                if count >= self.config.min_entity_observations and share >= self.config.entity_share_threshold:
                    findings.append(
                        HotspotFinding(
                            kind="product",
                            target=f"product_id={pid}",
                            metric_value=round(share, 3),
                            threshold=self.config.entity_share_threshold,
                            observations=count,
                            reason=(
                                f"product_id={pid} received {count}/{total_prod_refs} "
                                f"({share:.1%}) product-targeted queries (threshold {self.config.entity_share_threshold:.0%})."
                            ),
                        )
                    )

        # 2. Hot branches
        total_branch_refs = sum(monitor.branch_counts.values())
        if total_branch_refs >= self.config.min_entity_observations:
            for bid, count in monitor.branch_counts.items():
                share = count / total_branch_refs
                if count >= self.config.min_entity_observations and share >= self.config.entity_share_threshold:
                    findings.append(
                        HotspotFinding(
                            kind="branch",
                            target=f"branch_id={bid}",
                            metric_value=round(share, 3),
                            threshold=self.config.entity_share_threshold,
                            observations=count,
                            reason=(
                                f"branch_id={bid} received {count}/{total_branch_refs} "
                                f"({share:.1%}) branch-scoped queries (threshold {self.config.entity_share_threshold:.0%})."
                            ),
                        )
                    )

        # 3. Overloaded shards (DB executions only)
        shard_counts = monitor.shard_counts
        if len(shard_counts) >= 2:
            avg_shard_load = sum(shard_counts.values()) / len(shard_counts)
            if avg_shard_load > 0:
                for shard_name, count in sorted(shard_counts.items()):
                    ratio = count / avg_shard_load
                    if count >= self.config.min_entity_observations and ratio >= self.config.shard_skew_ratio:
                        findings.append(
                            HotspotFinding(
                                kind="shard",
                                target=shard_name,
                                metric_value=round(ratio, 2),
                                threshold=self.config.shard_skew_ratio,
                                observations=count,
                                reason=(
                                    f"{shard_name} handled {count} DB queries ({ratio:.2f}x shard average "
                                    f"{avg_shard_load:.1f}; threshold {self.config.shard_skew_ratio:.2f}x)."
                                ),
                            )
                        )

        # 4. High average DB latency query types
        for qtype, qdata in summary["query_types"].items():
            db_cnt = qdata["db_count"]
            avg_db_ms = qdata["avg_db_ms"]
            if db_cnt >= 2 and avg_db_ms >= self.config.slow_query_avg_ms:
                findings.append(
                    HotspotFinding(
                        kind="slow_query_type",
                        target=qtype,
                        metric_value=avg_db_ms,
                        threshold=self.config.slow_query_avg_ms,
                        observations=db_cnt,
                        reason=(
                            f"{qtype} averaged {avg_db_ms:.1f} ms across {db_cnt} DB executions "
                            f"(threshold {self.config.slow_query_avg_ms:.1f} ms)."
                        ),
                    )
                )

        return findings
