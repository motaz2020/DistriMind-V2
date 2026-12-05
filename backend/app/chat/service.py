"""Chat orchestration use cases.

A conversation message becomes an AgentExecution. The deterministic agent pipeline
runs, proposed actions are persisted as approvals, and the resulting assistant
message is stored. Every stage writes an ExecutionEvent so the SSE endpoint and
frontends can follow progress regardless of which process handled the request.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.llm.intent import summarise_history
from app.agents.orchestrator.graph import Orchestrator, PlanResult, start_approval_run
from app.auth.authorization import resolve_retailer_scope
from app.auth.permissions import ensure_agent_allowed
from app.chat.schemas import (
    ConversationCreateRequest,
    ConversationUpdateRequest,
    SendMessageRequest,
    SendMessageResponse,
)
from app.core.config import Settings, get_settings
from app.core.enums import (
    ApprovalStatus,
    ConversationMode,
    ExecutionStatus,
    MessageRole,
)
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.db.models.agent import AgentExecution, ApprovalRequest
from app.db.models.chat import Conversation
from app.db.models.identity import User
from app.db.session import SessionLocal
from app.repositories.approvals import ApprovalRepository
from app.repositories.audit import AuditRepository
from app.repositories.chat import ConversationRepository
from app.repositories.executions import ExecutionRepository

logger = get_logger(__name__)

ACTIVE_STATUSES = {ExecutionStatus.PENDING, ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_APPROVAL}


class ChatService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.conversations = ConversationRepository(session)
        self.executions = ExecutionRepository(session)
        self.approvals = ApprovalRepository(session)
        self.audit = AuditRepository(session)

    # ------------------------------------------------------------------ conversations
    async def create_conversation(
        self, user: User, payload: ConversationCreateRequest
    ) -> Conversation:
        if payload.selected_agent:
            ensure_agent_allowed(user.role.name, payload.selected_agent)
        conversation = await self.conversations.create(
            user_id=user.id,
            title=payload.title or "New conversation",
            mode=payload.mode,
            selected_agent=payload.selected_agent,
        )
        await self.audit.record(
            user_id=user.id,
            action="conversation.created",
            resource_type="conversation",
            resource_id=str(conversation.id),
            details={"mode": payload.mode.value, "agent": payload.selected_agent},
        )
        await self.session.commit()
        return conversation

    async def list_conversations(
        self, user: User, *, limit: int, offset: int, include_archived: bool
    ) -> tuple[list[Conversation], int]:
        return await self.conversations.list_for_user(
            user_id=user.id, limit=limit, offset=offset, include_archived=include_archived
        )

    async def get_conversation(self, user: User, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.conversations.get_for_user(conversation_id, user.id)
        if conversation is None:
            raise NotFoundError("Conversation not found")
        return conversation

    async def update_conversation(
        self, user: User, conversation_id: uuid.UUID, payload: ConversationUpdateRequest
    ) -> Conversation:
        conversation = await self.get_conversation(user, conversation_id)
        if payload.selected_agent:
            ensure_agent_allowed(user.role.name, payload.selected_agent)
        conversation = await self.conversations.update(
            conversation,
            title=payload.title,
            mode=payload.mode,
            selected_agent=payload.selected_agent,
            is_archived=payload.is_archived,
        )
        await self.session.commit()
        return conversation

    async def delete_conversation(self, user: User, conversation_id: uuid.UUID) -> None:
        conversation = await self.get_conversation(user, conversation_id)
        await self.session.delete(conversation)
        await self.audit.record(
            user_id=user.id,
            action="conversation.deleted",
            resource_type="conversation",
            resource_id=str(conversation_id),
        )
        await self.session.commit()

    async def list_messages(
        self, user: User, conversation_id: uuid.UUID, *, limit: int, offset: int
    ):
        await self.get_conversation(user, conversation_id)
        return await self.conversations.list_messages(
            conversation_id=conversation_id, limit=limit, offset=offset
        )

    async def message_count(self, conversation_id: uuid.UUID) -> int:
        _, total = await self.conversations.list_messages(conversation_id=conversation_id, limit=1, offset=0)
        return total

    # ------------------------------------------------------------------ message flow
    async def prepare_execution(
        self,
        user: User,
        conversation: Conversation,
        payload: SendMessageRequest,
    ) -> tuple[AgentExecution, list[dict[str, str]], list[uuid.UUID] | None]:
        mode = payload.mode or conversation.mode
        selected_agent = payload.agent or conversation.selected_agent
        if mode == ConversationMode.DIRECT and not selected_agent:
            raise PermissionDeniedError("Direct mode requires an agent to be selected")
        if selected_agent:
            ensure_agent_allowed(user.role.name, selected_agent)

        active = await self._active_execution(conversation.id)
        if active is not None:
            raise ConflictError(
                "A previous message is still being processed in this conversation; wait for it to finish"
            )

        history = await self.conversations.recent_messages(
            conversation_id=conversation.id, limit=self.settings.conversation_context_messages
        )
        history_payload = summarise_history(history)
        retailer_ids = await resolve_retailer_scope(self.session, user)
        thread_id = f"execution:{uuid.uuid4()}"
        execution = await self.executions.create(
            conversation_id=conversation.id,
            user_id=user.id,
            thread_id=thread_id,
            mode=mode.value,
            input_text=payload.content,
            selected_agents=[selected_agent] if selected_agent else None,
            meta={"parameters": payload.parameters},
        )
        await self.conversations.add_message(
            conversation_id=conversation.id,
            role=MessageRole.USER,
            content=payload.content,
            execution_id=execution.id,
        )
        await self.conversations.touch(conversation)
        await self.executions.add_event(
            execution_id=execution.id,
            event_type="started",
            payload={"content": payload.content[:500]},
        )
        await self.session.commit()
        return execution, history_payload, retailer_ids

    async def _active_execution(self, conversation_id: uuid.UUID) -> AgentExecution | None:
        from sqlalchemy import select

        result = await self.session.execute(
            select(AgentExecution)
            .where(
                AgentExecution.conversation_id == conversation_id,
                AgentExecution.status.in_(list(ACTIVE_STATUSES)),
            )
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def process_execution(
        self,
        *,
        execution_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        retailer_ids: list[uuid.UUID] | None,
        history: list[dict[str, str]],
        payload: SendMessageRequest,
    ) -> SendMessageResponse:
        async with SessionLocal() as session:
            service = ChatService(session, self.settings)
            try:
                return await service._run_execution(
                    execution_id=execution_id,
                    conversation_id=conversation_id,
                    user_id=user_id,
                    retailer_ids=retailer_ids,
                    history=history,
                    payload=payload,
                )
            except Exception as exc:
                await session.rollback()
                logger.error("execution_failed", execution_id=str(execution_id), error=str(exc), exc_info=True)
                async with SessionLocal() as failure_session:
                    await ChatService(failure_session, self.settings)._fail_execution(execution_id, str(exc))
                raise

    async def _run_execution(
        self,
        *,
        execution_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        retailer_ids: list[uuid.UUID] | None,
        history: list[dict[str, str]],
        payload: SendMessageRequest,
    ) -> SendMessageResponse:
        from app.db.models.identity import User as UserModel

        execution = await self.executions.get(execution_id)
        if execution is None:
            raise NotFoundError("Execution not found")
        user = await self.session.get(UserModel, user_id)
        if user is None:
            raise NotFoundError("User not found")
        conversation = await self.session.get(Conversation, conversation_id)
        if conversation is None:
            raise NotFoundError("Conversation not found")

        await self.executions.set_status(execution, ExecutionStatus.RUNNING)
        await self.executions.add_event(execution_id=execution.id, event_type="routing", payload={"mode": execution.mode})
        await self.session.commit()

        orchestrator = Orchestrator(self.session, self.settings)
        mode = payload.mode or conversation.mode
        selected_agent = payload.agent or conversation.selected_agent
        plan: PlanResult = await orchestrator.plan(
            message=payload.content,
            user=user,
            retailer_ids=retailer_ids,
            mode=mode.value if hasattr(mode, "value") else str(mode),
            selected_agent=selected_agent,
            history=history,
            parameters=payload.parameters,
        )

        selected_values = [agent.value for agent in plan.selected_agents]
        await self.executions.set_status(execution, ExecutionStatus.RUNNING, selected_agents=selected_values)
        for agent in plan.selected_agents:
            await self.executions.add_event(
                execution_id=execution.id,
                event_type="agent_started",
                agent_name=agent.value,
            )
        for result in plan.results:
            await self.executions.add_event(
                execution_id=execution.id,
                event_type="agent_completed",
                agent_name=result.agent.value,
                payload={"status": result.status, "summary": result.summary[:800]},
            )
        await self.session.commit()

        approval_id: uuid.UUID | None = None
        if plan.proposed_actions:
            approval = await self._create_approval(execution, user, plan)
            approval_id = approval.id
            await self.executions.set_status(
                execution, ExecutionStatus.AWAITING_APPROVAL, output_text=plan.response_text
            )
            await self.executions.add_event(
                execution_id=execution.id,
                event_type="approval_required",
                payload={"approval_id": str(approval.id), "summary": approval.summary},
            )
            message = await self.conversations.add_message(
                conversation_id=conversation.id,
                role=MessageRole.ASSISTANT,
                content=plan.response_text,
                agent_name=selected_values[0] if selected_values else None,
                execution_id=execution.id,
                meta={"approval_id": str(approval.id), "selected_agents": selected_values},
            )
            await self.conversations.touch(conversation)
            await self.audit.record(
                user_id=user.id,
                action="chat.execution_awaiting_approval",
                resource_type="agent_execution",
                resource_id=str(execution.id),
                details={"approval_id": str(approval.id), "agents": selected_values},
            )
            await self.session.commit()
            # Record the interrupted graph state so the later manager decision resumes
            # exactly this approval, even in a different API process.
            await start_approval_run(
                approval_id=approval.id,
                execution_id=execution.id,
                action_type=approval.action_type,
                summary=approval.summary,
                payload=approval.payload,
                requested_by_id=user.id,
            )
            return SendMessageResponse(
                execution_id=execution.id,
                conversation_id=conversation.id,
                status=ExecutionStatus.AWAITING_APPROVAL,
                message=MessageOutShim(message),
                approval_id=approval.id,
                selected_agents=selected_values,
            )

        await self._complete_execution(execution, conversation, user, plan, selected_values)
        await self.session.commit()
        message = await self._last_assistant_message(conversation.id)
        return SendMessageResponse(
            execution_id=execution.id,
            conversation_id=conversation.id,
            status=ExecutionStatus.COMPLETED,
            message=MessageOutShim(message),
            selected_agents=selected_values,
        )

    async def _create_approval(
        self, execution: AgentExecution, user: User, plan: PlanResult
    ) -> ApprovalRequest:
        primary = plan.proposed_actions[0]
        payload: dict[str, Any] = dict(primary.payload)
        payload["_meta"] = {
            "primary": primary.model_dump(mode="json"),
            "actions": [action.model_dump(mode="json") for action in plan.proposed_actions],
            "agent_results": [
                {"agent": result.agent.value, "summary": result.summary, "status": result.status}
                for result in plan.results
            ],
            "selected_agents": [agent.value for agent in plan.selected_agents],
        }
        if len(plan.proposed_actions) > 1:
            summary = f"{len(plan.proposed_actions)} actions proposed by {primary.action_type}: {primary.summary}"
        else:
            summary = primary.summary
        approval = await self.approvals.create(
            execution_id=execution.id,
            thread_id=execution.thread_id,
            action_type=primary.action_type,
            summary=summary[:500],
            payload=payload,
            requested_by_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(minutes=self.settings.approval_expiry_minutes),
        )
        await self.session.flush()
        return approval

    async def _complete_execution(
        self,
        execution: AgentExecution,
        conversation: Conversation,
        user: User,
        plan: PlanResult,
        selected_values: list[str],
    ) -> None:
        await self.executions.set_status(execution, ExecutionStatus.COMPLETED, output_text=plan.response_text)
        await self.conversations.add_message(
            conversation_id=conversation.id,
            role=MessageRole.ASSISTANT,
            content=plan.response_text,
            agent_name=selected_values[0] if selected_values else None,
            execution_id=execution.id,
            meta={
                "selected_agents": selected_values,
                "reasoning": plan.reasoning,
                "agents": [
                    {
                        "agent": result.agent.value,
                        "summary": result.summary,
                        "status": result.status,
                        "data": result.data,
                    }
                    for result in plan.results
                ],
            },
        )
        await self.conversations.touch(conversation)
        await self.executions.add_event(
            execution_id=execution.id, event_type="completed", payload={"agents": selected_values}
        )
        await self.audit.record(
            user_id=user.id,
            action="chat.execution_completed",
            resource_type="agent_execution",
            resource_id=str(execution.id),
            details={"agents": selected_values},
        )

    async def _last_assistant_message(self, conversation_id: uuid.UUID):
        messages, _ = await self.conversations.list_messages(
            conversation_id=conversation_id, limit=100, offset=0
        )
        for message in reversed(messages):
            if message.role == MessageRole.ASSISTANT:
                return message
        raise RuntimeError("Assistant message was not persisted")

    async def _fail_execution(self, execution_id: uuid.UUID, error: str) -> None:
        execution = await self.executions.get(execution_id)
        if execution is None:
            return
        await self.executions.set_status(execution, ExecutionStatus.FAILED, error=error[:2000])
        await self.executions.add_event(
            execution_id=execution.id, event_type="error", payload={"error": error[:800]}
        )
        await self.session.commit()

    # ------------------------------------------------------------------ read APIs
    async def get_execution(self, user: User, execution_id: uuid.UUID) -> AgentExecution:
        execution = await self.executions.get(execution_id)
        if execution is None:
            raise NotFoundError("Execution not found")
        if execution.user_id != user.id and user.role.name != "manager":
            raise PermissionDeniedError("You cannot view this execution")
        return execution

    async def execution_events(self, user: User, execution_id: uuid.UUID):
        execution = await self.get_execution(user, execution_id)
        return await self.executions.list_events(execution.id)

    async def wait_for_terminal(
        self, execution_id: uuid.UUID, *, timeout_seconds: float = 120.0
    ) -> AgentExecution:
        deadline = asyncio.get_event_loop().time() + timeout_seconds
        while True:
            async with SessionLocal() as session:
                execution = await ExecutionRepository(session).get(execution_id)
                if execution is None:
                    raise NotFoundError("Execution not found")
                if execution.status in {
                    ExecutionStatus.COMPLETED,
                    ExecutionStatus.REJECTED,
                    ExecutionStatus.FAILED,
                    ExecutionStatus.AWAITING_APPROVAL,
                }:
                    return execution
            if asyncio.get_event_loop().time() >= deadline:
                return execution
            await asyncio.sleep(self.settings.stream_poll_interval_seconds)


def MessageOutShim(message: Any):
    from app.chat.schemas import MessageOut

    return MessageOut.from_model(message)
