"""Async Redis connection manager with health checks and JSON cache helpers."""

from __future__ import annotations

import json
from typing import Any

from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RedisManager:
    def __init__(self) -> None:
        self._client: Redis | None = None

    @property
    def client(self) -> Redis | None:
        return self._client

    async def connect(self) -> None:
        settings = get_settings()
        if not settings.redis_enabled:
            logger.info("redis_disabled")
            return
        self._client = Redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
        try:
            await self._client.ping()
            logger.info("redis_connected")
        except Exception as exc:  # pragma: no cover - depends on infrastructure
            logger.warning("redis_unavailable", error=str(exc))

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def ping(self) -> bool:
        if self._client is None:
            return False
        try:
            return bool(await self._client.ping())
        except Exception:
            return False

    async def get_json(self, key: str) -> Any | None:
        if self._client is None:
            return None
        raw = await self._client.get(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any, ttl_seconds: int = 300) -> None:
        if self._client is None:
            return
        await self._client.set(key, json.dumps(value, default=str), ex=ttl_seconds)

    async def delete(self, *keys: str) -> None:
        if self._client is None or not keys:
            return
        await self._client.delete(*keys)


redis_manager = RedisManager()


async def get_redis() -> Redis | None:
    return redis_manager.client
