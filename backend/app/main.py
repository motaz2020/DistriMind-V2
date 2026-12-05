"""FastAPI application factory and lifespan wiring."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.agents.checkpointer import initialise_checkpointer, shutdown_checkpointer
from app.agents.orchestrator.graph import reset_approval_graph
from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.error_handlers import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import RequestContextMiddleware
from app.core.redis import redis_manager
from app.db.session import dispose_engine
from app.observability.langfuse import configure_langfuse, flush_langfuse

logger = get_logger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)
    configure_langfuse(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("application_starting", env=settings.app_env, version=settings.app_version)
        await initialise_checkpointer(settings)
        if settings.redis_enabled:
            try:
                await redis_manager.connect()
            except Exception as exc:
                logger.warning("redis_unavailable_at_startup", error=str(exc))
        yield
        logger.info("application_stopping")
        await redis_manager.close()
        await shutdown_checkpointer()
        await dispose_engine()
        flush_langfuse(settings)

    app = FastAPI(
        title="DistriMind API",
        description=(
            "Multi-agent retail and distribution management platform. "
            "Five specialised agents, human-in-the-loop approvals and role-scoped business data."
        ),
        version=settings.app_version,
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    if settings.trusted_host_list and "*" not in settings.trusted_host_list:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-Correlation-ID"],
            expose_headers=["X-Request-ID", "X-Correlation-ID", "X-Response-Time-MS"],
        )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(RequestContextMiddleware)

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health/ready",
        }

    return app


app = create_app()


def reset_app_for_tests() -> None:
    """Clear cached graph/checkpointer objects between test sessions."""
    reset_approval_graph()
