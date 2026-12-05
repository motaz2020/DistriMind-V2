"""Agent execution and execution-event repository."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select

from app.core.enums import ExecutionStatus
from app.db.models.agent import AgentExecution, ExecutionEvent
from app.repositories.base import BaseRepository


class ExecutionRepository(BaseRepository[AgentExecution]):
    model = AgentExecution

    async def create(
        self,
        *,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        thread_id: str,
        mode: str,
        input_text: str,
        selected_agents: list[str] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> AgentExecution:
        execution = AgentExecution(
            conversation_id=conversation_id,
            user_id=user_id,
            thread_id=thread_id,
            mode=mode,
            status=ExecutionStatus.PENDING,
            input_text=input_text,
            selected_agents=selected_agents,
            meta=meta,
            started_at=datetime.now(UTC),
        )
        return await self.add(execution)

    async def get_with_relations(self, execution_id: uuid.UUID) -> AgentExecution | None:
        result = await self.session.execute(
            select(AgentExecution).where(AgentExecution.id == execution_id)
        )
        return result.scalar_one_or_none()

    async def set_status(
        self,
        execution: AgentExecution,
        status: ExecutionStatus,
        *,
        output_text: str | None = None,
        error: str | None = None,
        selected_agents: list[str] | None = None,
    ) -> AgentExecution:
        execution.status = status
        if output_text is not None:
            execution.output_text = output_text
        if error is not None:
            execution.error = error
        if selected_agents is not None:
            execution.selected_agents = selected_agents
        if status in {
            ExecutionStatus.COMPLETED,
            ExecutionStatus.REJECTED,
            ExecutionStatus.FAILED,
        }:
            execution.completed_at = datetime.now(UTC)
        await self.session.flush()
        return execution

    async def add_event(
        self,
        *,
        execution_id: uuid.UUID,
        event_type: str,
        agent_name: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> ExecutionEvent:
        event = ExecutionEvent(
            execution_id=execution_id,
            event_type=event_type,
            agent_name=agent_name,
            payload=payload,
            created_at=datetime.now(UTC),
        )
        return await self.add(event)

    async def list_events(self, execution_id: uuid.UUID) -> list[ExecutionEvent]:
        result = await self.session.execute(
            select(ExecutionEvent)
            .where(ExecutionEvent.execution_id == execution_id)
            .order_by(ExecutionEvent.created_at.asc())
        )
        return list(result.scalars().all())

    async def count_events(self, execution_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count(ExecutionEvent.id)).where(ExecutionEvent.execution_id == execution_id)
        )
        return int(result.scalar_one())
