"""Celery tasks. Each task is idempotent and safe to retry.

External side effects are bounded: the tasks operate on deterministic business
records and never call an LLM. Failures are persisted (approval state, job status)
before they are retried.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any, Coroutine

from celery.exceptions import SoftTimeLimitExceeded

from app.core.logging import get_logger
from app.workers.celery_app import celery_app

logger = get_logger(__name__)


def _run(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run an async task body from a synchronous Celery worker process."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    # A running loop means we were invoked from an async context (tests/inline).
    import anyio

    return anyio.from_thread.run(lambda: coro)


@celery_app.task(
    name="app.workers.tasks.expire_approvals",
    autoretry_for=(Exception,),
    max_retries=3,
    retry_backoff=True,
    retry_jitter=True,
)
def expire_approvals() -> dict[str, Any]:
    async def _body() -> dict[str, Any]:
        from app.approvals.service import ApprovalService
        from app.db.session import session_scope

        async with session_scope() as session:
            count = await ApprovalService(session).expire_pending()
        return {"expired": count, "at": datetime.now(UTC).isoformat()}

    try:
        result = _run(_body())
        logger.info("celery_expire_approvals_completed", **result)
        return result
    except SoftTimeLimitExceeded as exc:
        logger.warning("celery_expire_approvals_timeout", error=str(exc))
        raise


@celery_app.task(
    name="app.workers.tasks.refresh_knowledge_index",
    autoretry_for=(Exception,),
    max_retries=2,
    retry_backoff=True,
)
def refresh_knowledge_index(force: bool = False) -> dict[str, Any]:
    async def _body() -> dict[str, Any]:
        from app.core.config import get_settings
        from app.services.rag.service import RAGService

        service = RAGService(get_settings())
        if force:
            return await service.rebuild()
        ready = await service.ensure_index()
        return {"ready": ready, **service.stats()}

    result = _run(_body())
    logger.info("celery_knowledge_index_refreshed", **{k: v for k, v in result.items() if k != "categories"})
    return result


@celery_app.task(
    name="app.workers.tasks.plan_daily_deliveries",
    autoretry_for=(Exception,),
    max_retries=3,
    retry_backoff=True,
)
def plan_daily_deliveries(planned_date: str | None = None) -> dict[str, Any]:
    async def _body() -> dict[str, Any]:
        from app.core.config import get_settings
        from app.db.session import session_scope
        from app.services.routing_service import RoutingService

        target = date.fromisoformat(planned_date) if planned_date else date.today() + timedelta(days=1)
        async with session_scope() as session:
            result = await RoutingService(session, get_settings()).plan_delivery_route(planned_date=target)
        return {
            "planned_date": target.isoformat(),
            "status": result.get("status"),
            "stops": len(result.get("stops", [])),
            "distance_km": result.get("total_distance_km"),
        }

    result = _run(_body())
    logger.info("celery_daily_deliveries_planned", **result)
    return result
