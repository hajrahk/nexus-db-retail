"""Benchmark report listing, retrieval, and execution endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from nexus_db.api.dependencies import get_nexus_service
from nexus_db.api.schemas import BenchmarkReportSummary, BenchmarkRunRequest
from nexus_db.api.services.nexus_service import NexusService

router = APIRouter(prefix="/api/benchmarks", tags=["benchmarks"])


@router.get("", response_model=list[BenchmarkReportSummary])
def list_benchmarks(svc: NexusService = Depends(get_nexus_service)) -> list[BenchmarkReportSummary]:
    return svc.list_benchmarks()


@router.get("/{report_id}")
def get_benchmark(report_id: str, svc: NexusService = Depends(get_nexus_service)) -> dict[str, Any]:
    return svc.get_benchmark(report_id)


@router.post("/run")
def run_benchmarks(
    payload: BenchmarkRunRequest,
    svc: NexusService = Depends(get_nexus_service),
) -> dict[str, Any]:
    return svc.run_benchmarks(payload)
