"""Conversation orchestration and the LangGraph human-in-the-loop approval graph.

Two graphs are used:

* planning is a plain deterministic pipeline (intent routing, agent execution);
* the approval graph is a small LangGraph state machine that raises a LangGraph
  ``interrupt`` before applying an approved action and resumes later with the
  persisted decision. This keeps HITL semantics in the graph runtime instead of
  ad-hoc application code while leaving numeric/business logic deterministic.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.executor import ApprovalExecutor
from app.agents.llm.intent import IntentRouter
from app.agents.registry import build_agents
from app.agents.schemas import AgentRequest, AgentResult, ProposedAction
from app.auth.permissions import allowed_agents
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.core.metrics import AGENT_DURATION, AGENT_EXECUTIONS

logger = get_logger(__name__)


class PlanResult:
    def __init__(
        self,
        *,
        selected_agents: list[AgentName],
        results: list[AgentResult],
        proposed_actions: list[ProposedAction],
        response_text: str,
        reasoning: str,
    ) -> None:
        self.selected_agents = selected_agents
        self.results = results
        self.proposed_actions = proposed_actions
        self.response_text = response_text
        self.reasoning = reasoning


class Orchestrator:
    """Deterministic agent pipeline with optional LLM intent routing."""

    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.router = IntentRouter(self.settings)
        self.agents = build_agents(self.settings)

    async def plan(
        self,
        *,
        message: str,
        user: User,
        retailer_ids: list[uuid.UUID] | None,
        mode: str,
        selected_agent: str | None,
        history: list[dict[str, str]] | None = None,
        parameters: dict[str, Any] | None = None,
    ) -> PlanResult:
        permitted = allowed_agents(user.role.name)
        if mode == "direct":
            if not selected_agent:
                selected = []
                reasoning = "Direct mode requires an explicitly selected agent"
            else:
                try:
                    agent = AgentName(selected_agent)
                except ValueError:
                    agent = None
                selected = [agent] if agent and agent in permitted else []
                reasoning = "Agent explicitly selected by the user"
        else:
            selected, reasoning = await self.router.route(message, user.role.name, permitted, history or [])

        if not selected:
            return PlanResult(
                selected_agents=[],
                results=[],
                proposed_actions=[],
                response_text=(
                    "Your role is not permitted to run that agent. "
                    "Ask a manager if you need additional access."
                ),
                reasoning=reasoning,
            )

        results: list[AgentResult] = []
        for agent_name in selected:
            agent = self.agents.get(agent_name)
            if agent is None:
                continue
            request = AgentRequest(
                message=message,
                user_id=user.id,
                role=user.role.name,
                retailer_ids=retailer_ids,
                parameters=parameters or {},
            )
            started = time.perf_counter()
            status = "error"
            try:
                result = await agent.run(self.session, request)  # type: ignore[attr-defined]
                status = result.status
            except Exception as exc:  # never let one agent break the whole graph
                logger.error("agent_execution_failed", agent=agent_name.value, error=str(exc), exc_info=True)
                result = AgentResult(
                    agent=agent_name,
                    status="error",
                    summary=f"The {agent_name.value} agent failed to complete: {exc}",
                    error=str(exc),
                )
            finally:
                AGENT_DURATION.labels(agent=agent_name.value).observe(time.perf_counter() - started)
                AGENT_EXECUTIONS.labels(agent=agent_name.value, status=status).inc()
            results.append(result)

        proposed: list[ProposedAction] = []
        for result in results:
            proposed.extend(action for action in result.proposed_actions if action.approval_required)

        response_text = self._compose(results, proposed)
        return PlanResult(
            selected_agents=selected,
            results=results,
            proposed_actions=proposed,
            response_text=response_text,
            reasoning=reasoning,
        )

    def _compose(self, results: list[AgentResult], proposed: list[ProposedAction]) -> str:
        sections: list[str] = []
        for result in results:
            label = result.agent.value.replace("_", " ").title()
            sections.append(f"**{label} Agent**\n{result.summary}")
        if proposed:
            sections.append(
                f"**Approval required**\n{len(proposed)} proposed action(s) are waiting for a manager decision. "
                "Open the approvals queue to review the full payload before anything is executed."
            )
        if not sections:
            return "No agent produced a result for this request."
        return "\n\n".join(sections)


# --------------------------------------------------------------------------- graph
class ApprovalState(TypedDict, total=False):
    approval_id: str
    execution_id: str
    action_type: str
    summary: str
    payload: dict[str, Any]
    approved_by_id: str
    requested_by_id: str | None
    decision_reason: str
    decision: dict[str, Any]
    execution_result: dict[str, Any] | None
    status: str


async def _await_decision(state: ApprovalState) -> ApprovalState:
    """Offer the decision to the graph and interrupt until it is resumed."""
    if state.get("decision"):
        return state
    resume_value = interrupt(
        {
            "approval_id": state.get("approval_id"),
            "action_type": state.get("action_type"),
            "summary": state.get("summary"),
            "payload": state.get("payload"),
            "message": "Manager approval is required before this action can run.",
        }
    )
    decision = resume_value if isinstance(resume_value, dict) else {"approved": bool(resume_value)}
    return {"decision": decision}


async def _apply_action(state: ApprovalState) -> Command:
    decision = state.get("decision") or {}
    if not decision.get("approved"):
        return Command(
            update={
                "status": "rejected",
                "execution_result": {
                    "rejected": True,
                    "reason": decision.get("reason") or state.get("decision_reason") or "Rejected by approver",
                },
            },
            goto="finish",
        )
    from app.db.session import session_scope

    async with session_scope() as session:
        executor = ApprovalExecutor(session)
        result = await executor.execute(
            action_type=state["action_type"],
            payload=state.get("payload") or {},
            decision_reason=decision.get("reason") or state.get("decision_reason") or "",
            approved_by_id=uuid.UUID(state["approved_by_id"]),
            requested_by_id=uuid.UUID(state["requested_by_id"]) if state.get("requested_by_id") else None,
        )
    return Command(
        update={"status": "executed", "execution_result": result},
        goto="finish",
    )


async def _finish(state: ApprovalState) -> ApprovalState:
    return state


def build_approval_graph(checkpointer: Any):
    graph = StateGraph(ApprovalState)
    graph.add_node("await_decision", _await_decision)
    graph.add_node("apply_action", _apply_action)
    graph.add_node("finish", _finish)
    graph.add_edge(START, "await_decision")
    graph.add_edge("await_decision", "apply_action")
    graph.add_edge("finish", END)
    return graph.compile(checkpointer=checkpointer)


_approval_graph: Any | None = None


def get_approval_graph(checkpointer: Any | None = None):
    global _approval_graph
    if _approval_graph is None:
        if checkpointer is None:
            from app.agents.checkpointer import get_checkpointer

            checkpointer = get_checkpointer()
        _approval_graph = build_approval_graph(checkpointer)
    return _approval_graph


def reset_approval_graph() -> None:
    global _approval_graph
    _approval_graph = None


def approval_thread_id(approval_id: uuid.UUID | str) -> str:
    return f"approval:{approval_id}"


async def start_approval_run(
    *,
    approval_id: uuid.UUID,
    execution_id: uuid.UUID,
    action_type: str,
    summary: str,
    payload: dict[str, Any],
    requested_by_id: uuid.UUID | None,
    approved_by_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    graph = get_approval_graph()
    state: ApprovalState = {
        "approval_id": str(approval_id),
        "execution_id": str(execution_id),
        "action_type": action_type,
        "summary": summary,
        "payload": payload,
        "approved_by_id": str(approved_by_id) if approved_by_id else "",
        "requested_by_id": str(requested_by_id) if requested_by_id else None,
        "decision_reason": "",
    }
    config = {"configurable": {"thread_id": approval_thread_id(approval_id)}}
    result = await graph.ainvoke(state, config=config)
    return result


async def resume_approval_run(
    *,
    approval_id: uuid.UUID,
    approved: bool,
    reason: str,
    approved_by_id: uuid.UUID,
) -> dict[str, Any]:
    graph = get_approval_graph()
    config = {"configurable": {"thread_id": approval_thread_id(approval_id)}}
    result = await graph.ainvoke(
        Command(
            resume={"approved": approved, "reason": reason},
            update={"approved_by_id": str(approved_by_id)},
        ),
        config=config,
    )
    return result
