"""Pure ASGI request middleware: correlation IDs, timing, metrics, access logs."""

from __future__ import annotations

import time
import uuid
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import bind_request_context, clear_request_context, get_logger
from app.core.metrics import (
    ACTIVE_REQUESTS,
    API_ERRORS,
    API_LATENCY,
    API_REQUESTS,
)

logger = get_logger(__name__)

_IGNORED_LOG_PATHS = {"/metrics", "/health/live", "/health/ready", "/health"}


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope.get("headers", [])}
        request_id = headers.get("x-request-id") or uuid.uuid4().hex
        correlation_id = headers.get("x-correlation-id") or request_id
        client = scope.get("client")
        client_ip = client[0] if client else None
        method = scope.get("method", "GET")
        raw_path = scope.get("path", "/")

        bind_request_context(
            request_id=request_id,
            correlation_id=correlation_id,
            method=method,
            path=raw_path,
            client_ip=client_ip,
        )
        ACTIVE_REQUESTS.inc()
        started = time.perf_counter()
        response_status: dict[str, int] = {"status": 500}
        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                response_status["status"] = message["status"]
                response_headers: list[tuple[bytes, bytes]] = list(message.get("headers", []))
                response_headers.append((b"x-request-id", request_id.encode("latin-1")))
                response_headers.append((b"x-correlation-id", correlation_id.encode("latin-1")))
                elapsed_ms = (time.perf_counter() - started) * 1000
                response_headers.append((b"x-response-time-ms", f"{elapsed_ms:.2f}".encode("latin-1")))
                message["headers"] = response_headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            if not response_started:
                response_status["status"] = 500
            logger.error("request_failed", exc_info=True)
            raise
        finally:
            elapsed = time.perf_counter() - started
            route = scope.get("route")
            path_label: str = getattr(route, "path", raw_path) if route is not None else raw_path
            status = response_status["status"]
            ACTIVE_REQUESTS.dec()
            API_REQUESTS.labels(method=method, path=path_label, status=str(status)).inc()
            API_LATENCY.labels(method=method, path=path_label).observe(elapsed)
            if status >= 500:
                API_ERRORS.labels(method=method, path=path_label).inc()
            if raw_path not in _IGNORED_LOG_PATHS:
                log = logger.debug if status >= 400 else logger.info
                log(
                    "http_request",
                    status=status,
                    duration_ms=round(elapsed * 1000, 2),
                    query=str(scope.get("query_string", b""), "latin-1"),
                )
            clear_request_context()


def extract_request_context(scope: Scope) -> dict[str, Any]:
    """Utility for non-HTTP consumers (workers) that want correlation metadata."""
    headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope.get("headers", [])}
    return {
        "request_id": headers.get("x-request-id", uuid.uuid4().hex),
        "correlation_id": headers.get("x-correlation-id"),
    }
