"""FastAPI application entrypoint for NEXUS DB."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import psycopg

from nexus_db import config as root_config
from nexus_db.api.routes import benchmarks, caching, retail, sharding, system, workload
from nexus_db.api.services.nexus_service import NexusService
from nexus_db.sharding.query_models import ShardExecutionError, UnknownBranchError


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.nexus_service = NexusService()
    yield


def create_app(service: NexusService | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="NEXUS DB API",
        version="0.1.0",
        description="Workload-Aware Distributed Database Optimization Platform API",
        lifespan=None if service is not None else lifespan,
    )
    if service is not None:
        app.state.nexus_service = service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(root_config.app.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.exception_handler(UnknownBranchError)
    async def handle_unknown_branch(_req: Request, exc: UnknownBranchError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ValueError)
    async def handle_value_error(_req: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(FileNotFoundError)
    async def handle_not_found(_req: Request, exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ShardExecutionError)
    async def handle_shard_error(_req: Request, exc: ShardExecutionError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": str(exc), "failed_shards": list(exc.failed_shards.keys())},
        )

    @app.exception_handler(psycopg.Error)
    async def handle_pg_error(_req: Request, exc: psycopg.Error) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={"detail": f"PostgreSQL unavailable ({type(exc).__name__})."},
        )

    @app.exception_handler(RuntimeError)
    async def handle_runtime_error(_req: Request, exc: RuntimeError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    app.include_router(system.router)
    app.include_router(sharding.router)
    app.include_router(caching.router)
    app.include_router(workload.router)
    app.include_router(benchmarks.router)
    app.include_router(retail.router)

    return app


app = create_app()
