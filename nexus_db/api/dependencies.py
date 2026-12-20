"""FastAPI dependency providers."""

from __future__ import annotations

from fastapi import Request

from nexus_db.api.services.nexus_service import NexusService


def get_nexus_service(request: Request) -> NexusService:
    """Return the shared NexusService initialized during app lifespan."""
    return request.app.state.nexus_service
