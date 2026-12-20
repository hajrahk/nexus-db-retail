"""System health and overview endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.schemas import HealthResponse, OverviewResponse
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(svc: NexusService = Depends(get_nexus_service)) -> HealthResponse:
    return svc.get_health()


@router.get("/overview", response_model=OverviewResponse)
def overview(svc: NexusService = Depends(get_nexus_service)) -> OverviewResponse:
    return svc.get_overview()
