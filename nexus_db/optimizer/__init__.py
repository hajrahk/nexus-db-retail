"""Workload monitoring, classification, hotspot detection, and optimization advisor."""

from nexus_db.optimizer.advisor import OptimizationAdvisor
from nexus_db.optimizer.classifier import classify_query
from nexus_db.optimizer.detector import HotspotConfig, HotspotDetector
from nexus_db.optimizer.models import (
    AccessMode,
    HotspotFinding,
    OptimizationRecommendation,
    WorkloadCategory,
    WorkloadEvent,
)
from nexus_db.optimizer.monitor import WorkloadMonitor
from nexus_db.optimizer.telemetry import MongoTelemetryStore

__all__ = [
    "AccessMode",
    "HotspotConfig",
    "HotspotDetector",
    "HotspotFinding",
    "MongoTelemetryStore",
    "OptimizationAdvisor",
    "OptimizationRecommendation",
    "WorkloadCategory",
    "WorkloadEvent",
    "WorkloadMonitor",
    "classify_query",
]
