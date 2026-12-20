"""Sharding metadata and query execution endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.schemas import (
    QueryExecuteRequest,
    QueryExecuteResponse,
    ShardingPlacementResponse,
    ShardingStatsResponse,
)
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api", tags=["sharding"])


@router.get("/sharding/stats", response_model=ShardingStatsResponse)
def sharding_stats(svc: NexusService = Depends(get_nexus_service)) -> ShardingStatsResponse:
    return svc.get_sharding_stats()


@router.get("/sharding/placement", response_model=ShardingPlacementResponse)
def sharding_placement(svc: NexusService = Depends(get_nexus_service)) -> ShardingPlacementResponse:
    return svc.get_sharding_placement()


@router.post("/query/execute", response_model=QueryExecuteResponse)
def execute_query(
    payload: QueryExecuteRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> QueryExecuteResponse:
    return svc.execute_query(payload)
