"""Prometheus metric definitions shared by the API, agents and workers."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

API_REQUESTS = Counter(
    "distrimind_api_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)
API_LATENCY = Histogram(
    "distrimind_api_request_duration_seconds",
    "HTTP request latency",
    ["method", "path"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
API_ERRORS = Counter(
    "distrimind_api_errors_total",
    "HTTP responses with status >= 500",
    ["method", "path"],
)
ACTIVE_REQUESTS = Gauge(
    "distrimind_active_requests",
    "In-flight HTTP requests",
)

AGENT_EXECUTIONS = Counter(
    "distrimind_agent_executions_total",
    "Agent executions by status",
    ["agent", "status"],
)
AGENT_DURATION = Histogram(
    "distrimind_agent_execution_duration_seconds",
    "Agent execution duration",
    ["agent"],
    buckets=(0.05, 0.1, 0.5, 1, 2.5, 5, 10, 30, 60),
)
APPROVALS = Counter(
    "distrimind_approvals_total",
    "Approval decisions",
    ["action_type", "decision"],
)
CELERY_TASKS = Counter(
    "distrimind_celery_tasks_total",
    "Celery task outcomes",
    ["task", "status"],
)
CELERY_DURATION = Histogram(
    "distrimind_celery_task_duration_seconds",
    "Celery task duration",
    ["task"],
    buckets=(0.1, 0.5, 1, 5, 15, 60, 300, 900, 1800),
)
DEPENDENCY_HEALTH = Gauge(
    "distrimind_dependency_healthy",
    "Dependency health (1 healthy, 0 unhealthy)",
    ["dependency"],
)


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
