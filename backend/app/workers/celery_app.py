"""Celery application for background jobs (Redis broker/result backend)."""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

_settings = get_settings()

celery_app = Celery(
    "distrimind",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=_settings.celery_task_time_limit_seconds,
    task_soft_time_limit=_settings.celery_task_soft_time_limit_seconds,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_default_queue="distrimind",
    beat_schedule={
        "expire-pending-approvals": {
            "task": "app.workers.tasks.expire_approvals",
            "schedule": 300.0,
        },
        "refresh-knowledge-index": {
            "task": "app.workers.tasks.refresh_knowledge_index",
            "schedule": 6 * 3600.0,
        },
        "plan-daily-deliveries": {
            "task": "app.workers.tasks.plan_daily_deliveries",
            "schedule": 24 * 3600.0,
        },
    },
)
