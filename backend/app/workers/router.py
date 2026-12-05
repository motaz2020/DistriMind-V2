"""Background job submission and status API backed by Celery."""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.auth.dependencies import ManagerUser
from app.core.config import get_settings
from app.core.exceptions import BadRequestError
from app.core.schemas import APIModel
from app.workers.celery_app import celery_app
from app.workers.tasks import expire_approvals, plan_daily_deliveries, refresh_knowledge_index

router = APIRouter(prefix="/jobs", tags=["Background Jobs"])

TASKS: dict[str, Any] = {
    "expire_approvals": expire_approvals,
    "refresh_knowledge_index": refresh_knowledge_index,
    "plan_daily_deliveries": plan_daily_deliveries,
}


class JobCreateRequest(APIModel):
    task: str = Field(pattern="^(expire_approvals|refresh_knowledge_index|plan_daily_deliveries)$")
    args: list[Any] | None = None
    kwargs: dict[str, Any] | None = None


class JobSubmitted(APIModel):
    job_id: str
    task: str
    status: str
    accepted: bool
    external_worker_required: bool


class JobStatus(APIModel):
    job_id: str
    task: str | None
    status: str
    ready: bool
    successful: bool | None
    result: Any = None
    error: str | None = None


def _backend_configured() -> bool:
    settings = get_settings()
    return bool(settings.celery_broker_url and settings.redis_enabled)


@router.post("", response_model=JobSubmitted, status_code=status.HTTP_202_ACCEPTED)
async def submit_job(
    payload: JobCreateRequest,
    _: ManagerUser,
) -> JobSubmitted:
    task = TASKS.get(payload.task)
    if task is None:
        raise BadRequestError("Unknown job task")
    if not _backend_configured():
        raise BadRequestError(
            "Background jobs require Redis and a running Celery worker; set REDIS_ENABLED=true and start the worker."
        )
    async_result = task.apply_async(args=payload.args or [], kwargs=payload.kwargs or {})
    return JobSubmitted(
        job_id=str(async_result.id),
        task=payload.task,
        status="queued",
        accepted=True,
        external_worker_required=True,
    )


@router.get("/{job_id}", response_model=JobStatus)
async def job_status(
    job_id: uuid.UUID,
    _: ManagerUser,
) -> JobStatus:
    if not _backend_configured():
        raise BadRequestError("Background jobs require Redis and a running Celery worker")
    result = celery_app.AsyncResult(str(job_id))
    state = result.state
    payload: dict[str, Any] = {}
    if result.ready():
        if result.successful():
            payload["result"] = result.result
        else:
            payload["error"] = str(result.result)
    return JobStatus(
        job_id=str(job_id),
        task=result.name,
        status=state,
        ready=result.ready(),
        successful=result.successful() if result.ready() else None,
        result=payload.get("result"),
        error=payload.get("error"),
    )
