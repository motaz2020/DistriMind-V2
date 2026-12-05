"""Chat, execution and approval API schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import Field

from app.core.enums import ConversationMode, ExecutionStatus
from app.core.schemas import APIModel


class ExecutionEventType(str, Enum):
    STARTED = "started"
    ROUTING = "routing"
    AGENT_STARTED = "agent_started"
    AGENT_COMPLETED = "agent_completed"
    APPROVAL_REQUIRED = "approval_required"
    COMPLETED = "completed"
    ERROR = "error"
    HEARTBEAT = "heartbeat"


class ConversationCreateRequest(APIModel):
    title: str | None = Field(default=None, max_length=200)
    mode: ConversationMode = ConversationMode.AUTO
    selected_agent: str | None = Field(default=None, max_length=32)


class ConversationUpdateRequest(APIModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    mode: ConversationMode | None = None
    selected_agent: str | None = Field(default=None, max_length=32)
    is_archived: bool | None = None


class ConversationOut(APIModel):
    id: uuid.UUID
    title: str
    mode: str
    selected_agent: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime
    message_count: int = 0

    @classmethod
    def from_model(cls, conversation: Any, message_count: int = 0) -> "ConversationOut":
        return cls(
            id=conversation.id,
            title=conversation.title,
            mode=conversation.mode.value if hasattr(conversation.mode, "value") else str(conversation.mode),
            selected_agent=conversation.selected_agent,
            is_archived=conversation.is_archived,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            message_count=message_count,
        )


class MessageOut(APIModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    agent_name: str | None
    execution_id: uuid.UUID | None
    meta: dict[str, Any] | None
    created_at: datetime

    @classmethod
    def from_model(cls, message: Any) -> "MessageOut":
        role = message.role.value if hasattr(message.role, "value") else str(message.role)
        return cls(
            id=message.id,
            conversation_id=message.conversation_id,
            role=role,
            content=message.content,
            agent_name=message.agent_name,
            execution_id=message.execution_id,
            meta=message.meta,
            created_at=message.created_at,
        )


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class SendMessageRequest(APIModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: ConversationMode | None = None
    agent: str | None = Field(default=None, max_length=32)
    parameters: dict[str, Any] = Field(default_factory=dict)


class SendMessageResponse(APIModel):
    execution_id: uuid.UUID
    conversation_id: uuid.UUID
    status: ExecutionStatus
    message: MessageOut
    approval_id: uuid.UUID | None = None
    selected_agents: list[str] = Field(default_factory=list)


class ExecutionOut(APIModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    thread_id: str
    mode: str
    status: str
    selected_agents: list[str]
    input_text: str
    output_text: str | None
    error: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime

    @classmethod
    def from_model(cls, execution: Any) -> "ExecutionOut":
        return cls(
            id=execution.id,
            conversation_id=execution.conversation_id,
            thread_id=execution.thread_id,
            mode=execution.mode,
            status=execution.status.value if hasattr(execution.status, "value") else str(execution.status),
            selected_agents=list(execution.selected_agents or []),
            input_text=execution.input_text,
            output_text=execution.output_text,
            error=execution.error,
            started_at=execution.started_at,
            completed_at=execution.completed_at,
            created_at=execution.created_at,
        )


class ExecutionEventOut(APIModel):
    id: uuid.UUID
    event_type: str
    agent_name: str | None
    payload: dict[str, Any] | None
    created_at: datetime

    @classmethod
    def from_model(cls, event: Any) -> "ExecutionEventOut":
        return cls(
            id=event.id,
            event_type=event.event_type,
            agent_name=event.agent_name,
            payload=event.payload,
            created_at=event.created_at,
        )


class ApprovalOut(APIModel):
    id: uuid.UUID
    execution_id: uuid.UUID
    thread_id: str
    action_type: str
    status: str
    summary: str
    payload: dict[str, Any]
    requested_by_id: uuid.UUID | None
    decided_by_id: uuid.UUID | None
    decision_reason: str | None
    decided_at: datetime | None
    expires_at: datetime
    executed_at: datetime | None
    execution_result: dict[str, Any] | None
    created_at: datetime
    execution_status: str | None = None

    @classmethod
    def from_model(cls, approval: Any) -> "ApprovalOut":
        execution = getattr(approval, "execution", None)
        return cls(
            id=approval.id,
            execution_id=approval.execution_id,
            thread_id=approval.thread_id,
            action_type=approval.action_type,
            status=approval.status.value if hasattr(approval.status, "value") else str(approval.status),
            summary=approval.summary,
            payload=approval.payload,
            requested_by_id=approval.requested_by_id,
            decided_by_id=approval.decided_by_id,
            decision_reason=approval.decision_reason,
            decided_at=approval.decided_at,
            expires_at=approval.expires_at,
            executed_at=approval.executed_at,
            execution_result=approval.execution_result,
            created_at=approval.created_at,
            execution_status=(
                execution.status.value if execution is not None and hasattr(execution.status, "value") else None
            ),
        )


class ApprovalDecisionRequest(APIModel):
    reason: str | None = Field(default=None, max_length=2000)


class ApprovalStats(APIModel):
    pending: int
    approved: int
    rejected: int
    expired: int
    executed: int
    failed: int
