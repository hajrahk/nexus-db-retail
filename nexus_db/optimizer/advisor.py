"""Explainable, evidence-backed optimization recommendations (read-only advisor)."""

from __future__ import annotations

from nexus_db.optimizer.detector import HotspotDetector
from nexus_db.optimizer.models import HotspotFinding, OptimizationRecommendation
from nexus_db.optimizer.monitor import WorkloadMonitor


class OptimizationAdvisor:
    """Produces actionable recommendations from workload stats and detected hotspots."""

    def __init__(self, detector: HotspotDetector | None = None) -> None:
        self.detector = detector or HotspotDetector()

    def recommend(
        self,
        monitor: WorkloadMonitor,
    ) -> list[OptimizationRecommendation]:
        summary = monitor.get_summary()
        findings: list[HotspotFinding] = self.detector.detect(monitor)
        recommendations: list[OptimizationRecommendation] = []

        # 1. Repeated read query signatures
        repeated = [(sig, cnt) for sig, cnt in monitor.repeated_miss_signatures.items() if cnt >= 3]
        if repeated:
            top_sig, top_cnt = max(repeated, key=lambda x: x[1])
            recommendations.append(
                OptimizationRecommendation(
                    code="REPEATED_READ_PATTERN",
                    priority="high",
                    title="Repeated identical read queries observed",
                    action=(
                        f"'{top_sig[0]}' was executed {top_cnt} times with identical filters; "
                        f"review query batching or indexing to reduce redundant shard scans."
                    ),
                    evidence={
                        "repeated_signatures": len(repeated),
                        "top_query_type": top_sig[0],
                        "repeat_count": top_cnt,
                    },
                )
            )

        # 3. Translate detected hotspots into targeted advice
        for f in findings:
            if f.kind == "product":
                recommendations.append(
                    OptimizationRecommendation(
                        code="HOT_PRODUCT_REVIEW",
                        priority="medium",
                        title=f"High read concentration on {f.target}",
                        action=(
                            f"Keep {f.target} queries cached with an appropriate TTL and verify stock "
                            f"levels across branches."
                        ),
                        evidence={
                            "target": f.target,
                            "share": f.metric_value,
                            "observations": f.observations,
                        },
                    )
                )
            elif f.kind == "branch":
                recommendations.append(
                    OptimizationRecommendation(
                        code="HOT_BRANCH_REVIEW",
                        priority="medium",
                        title=f"Concentrated branch traffic on {f.target}",
                        action=(
                            f"Prioritize branch-level result caching for {f.target}; monitor its host "
                            f"shard before considering manual rebalancing."
                        ),
                        evidence={
                            "target": f.target,
                            "share": f.metric_value,
                            "observations": f.observations,
                        },
                    )
                )
            elif f.kind == "shard":
                recommendations.append(
                    OptimizationRecommendation(
                        code="OVERLOADED_SHARD",
                        priority="high",
                        title=f"Disproportionate query load on {f.target}",
                        action=(
                            f"Investigate branch traffic distribution on {f.target} and cache "
                            f"high-frequency single-shard queries targeting it."
                        ),
                        evidence={
                            "shard": f.target,
                            "skew_ratio": f.metric_value,
                            "observations": f.observations,
                        },
                    )
                )
            elif f.kind == "slow_query_type":
                recommendations.append(
                    OptimizationRecommendation(
                        code="SLOW_QUERY_OPTIMIZATION",
                        priority="high",
                        title=f"High average latency on {f.target}",
                        action=(
                            f"Cache {f.target} results (especially scatter-gather aggregations) or "
                            f"review index coverage and filter selectivity."
                        ),
                        evidence={
                            "query_type": f.target,
                            "avg_db_ms": f.metric_value,
                            "observations": f.observations,
                            "total_queries": summary["total_queries"],
                        },
                    )
                )

        return recommendations
