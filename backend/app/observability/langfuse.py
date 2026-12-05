"""Langfuse Cloud integration for LangChain/LangGraph traces.

Langfuse is optional. When disabled or when keys are missing, the application
runs normally without tracing. Credentials are read from environment variables
supported by the Langfuse SDK.
"""

from __future__ import annotations

import os
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def configure_langfuse(settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    if not cfg.langfuse_configured:
        logger.info("langfuse_disabled")
        return
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", cfg.langfuse_public_key or "")
    os.environ.setdefault("LANGFUSE_SECRET_KEY", cfg.langfuse_secret_key or "")
    os.environ.setdefault("LANGFUSE_HOST", cfg.langfuse_host)
    logger.info("langfuse_configured", host=cfg.langfuse_host)


def get_langfuse_callbacks(
    settings: Settings | None = None,
    *,
    metadata: dict[str, Any] | None = None,
) -> list[Any]:
    cfg = settings or get_settings()
    if not cfg.langfuse_configured:
        return []
    try:
        from langfuse.langchain import CallbackHandler

        handler = CallbackHandler(public_key=cfg.langfuse_public_key)
        if metadata:
            try:
                handler.metadata = metadata  # type: ignore[attr-defined]
            except Exception:
                pass
        return [handler]
    except Exception as exc:  # pragma: no cover - optional dependency/runtime
        logger.warning("langfuse_callback_failed", error=str(exc))
        return []


def flush_langfuse(settings: Settings | None = None) -> None:
    cfg = settings or get_settings()
    if not cfg.langfuse_configured:
        return
    try:
        import langfuse

        langfuse.get_client().flush()
    except Exception as exc:  # pragma: no cover - optional dependency/runtime
        logger.warning("langfuse_flush_failed", error=str(exc))
