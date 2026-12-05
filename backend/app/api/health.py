"""Health and readiness endpoints.

Liveness never touches dependencies. Readiness checks PostgreSQL, optional Redis,
and the LangGraph checkpointer so orchestration tooling can gate traffic safely.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from app.core.config import get_settings
from app.core.metrics import DEPENDENCY_HEALTH, metrics_payload
from app.core.redis import redis_manager
from app.core.schemas import HealthStatus
from app.db.session import SessionLocal

router = APIRouter(tags=["Health"])


@router.get("/health/live", response_model=HealthStatus)
async def liveness() -> HealthStatus:
    settings = get_settings()
    return HealthStatus(status="ok", checks={"process": "ok"}, version=settings.app_version)


async def _check_database() -> str:
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
        DEPENDENCY_HEALTH.labels(dependency="postgres").set(1)
        return "ok"
    except Exception:
        DEPENDENCY_HEALTH.labels(dependency="postgres").set(0)
        return "error"


async def _check_redis() -> str:
    settings = get_settings()
    if not settings.redis_enabled:
        return "disabled"
    try:
        healthy = await redis_manager.ping()
        DEPENDENCY_HEALTH.labels(dependency="redis").set(1 if healthy else 0)
        return "ok" if healthy else "error"
    except Exception:
        DEPENDENCY_HEALTH.labels(dependency="redis").set(0)
        return "error"


async def _check_checkpointer() -> str:
    try:
        from app.agents.checkpointer import get_checkpointer

        get_checkpointer()
        return "ok"
    except Exception:
        return "error"


@router.get("/health/ready", response_model=HealthStatus)
async def readiness(response: Response) -> HealthStatus:
    settings = get_settings()
    checks: dict[str, Any] = {
        "database": await _check_database(),
        "redis": await _check_redis(),
        "checkpointer": await _check_checkpointer(),
    }
    critical_ok = checks["database"] == "ok" and checks["checkpointer"] == "ok"
    if not critical_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthStatus(
        status="ok" if critical_ok else "degraded",
        checks={key: str(value) for key, value in checks.items()},
        version=settings.app_version,
    )


@router.get("/health", response_model=HealthStatus)
async def health(response: Response) -> HealthStatus:
    return await readiness(response)


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    payload, content_type = metrics_payload()
    return Response(content=payload, media_type=content_type)
