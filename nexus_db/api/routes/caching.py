"""Cache configuration, statistics, and invalidation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.schemas import (
    CacheActionResponse,
    CacheConfigSchema,
    CacheInvalidateRequest,
    CachePolicyUpdateRequest,
    CacheStatsSchema,
)
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api/cache", tags=["caching"])


@router.get("/stats", response_model=CacheStatsSchema)
def cache_stats(svc: NexusService = Depends(get_nexus_service)) -> CacheStatsSchema:
    return svc.get_cache_stats()


@router.get("/config", response_model=CacheConfigSchema)
def cache_config(svc: NexusService = Depends(get_nexus_service)) -> CacheConfigSchema:
    return svc.get_cache_config()


@router.post("/policy", response_model=CacheActionResponse)
def update_cache_policy(
    payload: CachePolicyUpdateRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> CacheActionResponse:
    return svc.update_cache_policy(payload)


@router.post("/clear", response_model=CacheActionResponse)
def clear_cache(svc: NexusService = Depends(get_nexus_service)) -> CacheActionResponse:
    return svc.clear_cache()


@router.post("/invalidate", response_model=CacheActionResponse)
def invalidate_cache(
    payload: CacheInvalidateRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> CacheActionResponse:
    return svc.invalidate_cache(payload)
