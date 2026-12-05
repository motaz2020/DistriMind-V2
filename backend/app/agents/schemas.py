"""Structured contracts exchanged between the orchestrator and agents."""

from __future__ import annotations

import uuid
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field

from app.core.enums import AgentName


class ProposedAction(BaseModel):
    action_type: str
    summary: str = Field(max_length=500)
    payload: dict[str, Any]
    approval_required: bool = True


class AgentRequest(BaseModel):
    message: str
    user_id: uuid.UUID
    role: str
    retailer_ids: list[uuid.UUID] | None = None
    conversation_id: uuid.UUID | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel):
    agent: AgentName
    status: Literal["ok", "error", "skipped"] = "ok"
    summary: str
    data: dict[str, Any] = Field(default_factory=dict)
    proposed_actions: list[ProposedAction] = Field(default_factory=list)
    error: str | None = None

    def to_state(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class Agent(Protocol):
    name: AgentName

    async def run(self, session: Any, request: AgentRequest) -> AgentResult:  # pragma: no cover - protocol
        ...
