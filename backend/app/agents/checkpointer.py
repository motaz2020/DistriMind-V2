"""LangGraph checkpointer lifecycle.

Production uses LangGraph's AsyncPostgresSaver so interrupts, approvals and resumptions
survive process restarts. Tests and constrained environments use MemorySaver.
The checkpointer is created once during application startup and shared by all requests.
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from typing import Any

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_stack: AsyncExitStack | None = None
_saver: Any | None = None


async def initialise_checkpointer(settings: Settings | None = None) -> Any:
    global _stack, _saver
    cfg = settings or get_settings()
    if _saver is not None:
        return _saver

    if cfg.checkpointer_backend == "memory":
        from langgraph.checkpoint.memory import MemorySaver

        _saver = MemorySaver()
        logger.info("checkpointer_initialised", backend="memory")
        return _saver

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        _stack = AsyncExitStack()
        saver = await _stack.enter_async_context(
            AsyncPostgresSaver.from_conn_string(cfg.postgres_dsn)
        )
        await saver.setup()
        _saver = saver
        logger.info("checkpointer_initialised", backend="postgres", schema=cfg.checkpointer_schema)
        return _saver
    except Exception as exc:
        logger.error("checkpointer_postgres_failed", error=str(exc))
        await shutdown_checkpointer()
        raise


async def shutdown_checkpointer() -> None:
    global _stack, _saver
    _saver = None
    if _stack is not None:
        await _stack.aclose()
        _stack = None


def get_checkpointer() -> Any:
    if _saver is None:
        raise RuntimeError("Checkpointer has not been initialised")
    return _saver
