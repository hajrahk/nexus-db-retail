"""Workload summary, hotspot detection, and optimization recommendation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.schemas import (
    HotspotFindingSchema,
    RecommendationSchema,
    WorkloadSummaryResponse,
)
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api/workload", tags=["workload"])


@router.get("/summary", response_model=WorkloadSummaryResponse)
def workload_summary(svc: NexusService = Depends(get_nexus_service)) -> WorkloadSummaryResponse:
    return svc.get_workload_summary()


@router.get("/hotspots", response_model=list[HotspotFindingSchema])
def workload_hotspots(svc: NexusService = Depends(get_nexus_service)) -> list[HotspotFindingSchema]:
    return svc.get_workload_hotspots()


@router.get("/recommendations", response_model=list[RecommendationSchema])
def workload_recommendations(svc: NexusService = Depends(get_nexus_service)) -> list[RecommendationSchema]:
    return svc.get_workload_recommendations()
