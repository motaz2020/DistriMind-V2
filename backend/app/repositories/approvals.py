"""Approval request repository with row-level locking for safe decisions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.enums import ApprovalStatus
from app.db.models.agent import AgentExecution, ApprovalRequest
from app.repositories.base import BaseRepository


class ApprovalRepository(BaseRepository[ApprovalRequest]):
    model = ApprovalRequest

    async def create(
        self,
        *,
        execution_id: uuid.UUID,
        thread_id: str,
        action_type: str,
        summary: str,
        payload: dict[str, Any],
        requested_by_id: uuid.UUID | None,
        expires_at: datetime,
    ) -> ApprovalRequest:
        approval = ApprovalRequest(
            execution_id=execution_id,
            thread_id=thread_id,
            action_type=action_type,
            summary=summary,
            payload=payload,
            requested_by_id=requested_by_id,
            expires_at=expires_at,
            status=ApprovalStatus.PENDING,
        )
        return await self.add(approval)

    async def get_for_update(self, approval_id: uuid.UUID) -> ApprovalRequest | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.id == approval_id)
            .with_for_update()
            .options(selectinload(ApprovalRequest.execution))
        )
        return result.scalar_one_or_none()

    async def get(self, approval_id: uuid.UUID) -> ApprovalRequest | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.id == approval_id)
            .options(selectinload(ApprovalRequest.execution))
        )
        return result.scalar_one_or_none()

    async def get_by_execution(self, execution_id: uuid.UUID) -> ApprovalRequest | None:
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.execution_id == execution_id)
            .order_by(ApprovalRequest.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_paginated(
        self, *, status: ApprovalStatus | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[ApprovalRequest], int]:
        filters = []
        if status is not None:
            filters.append(ApprovalRequest.status == status)
        stmt = (
            select(ApprovalRequest)
            .where(*filters)
            .options(selectinload(ApprovalRequest.execution))
            .order_by(ApprovalRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int(
            (await self.session.execute(select(func.count(ApprovalRequest.id)).where(*filters))).scalar_one()
        )
        return items, total

    async def list_expired_pending(self, *, limit: int = 100) -> list[ApprovalRequest]:
        now = datetime.now(UTC)
        result = await self.session.execute(
            select(ApprovalRequest)
            .where(ApprovalRequest.status == ApprovalStatus.PENDING, ApprovalRequest.expires_at < now)
            .options(selectinload(ApprovalRequest.execution))
            .order_by(ApprovalRequest.expires_at.asc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_execution(self, execution_id: uuid.UUID) -> AgentExecution | None:
        return await self.session.get(AgentExecution, execution_id)
