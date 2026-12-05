"""Approval review and decision workflow.

Decisions are transactional and idempotent:

* a row lock serialises concurrent manager decisions;
* only ``pending`` approvals may be decided;
* execution errors are captured on the approval and the parent execution;
* approved work is applied by the LangGraph approval graph, so an interrupted
  approval can be resumed safely after a process restart.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator.graph import resume_approval_run
from app.auth.schemas import UserOut
from app.chat.schemas import ApprovalOut, ApprovalStats
from app.core.config import Settings, get_settings
from app.core.enums import ApprovalStatus, AuditStatus, ExecutionStatus
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError
from app.core.logging import get_logger
from app.core.metrics import APPROVALS
from app.core.time import is_expired, utcnow
from app.db.models.agent import AgentExecution, ApprovalRequest
from app.db.models.identity import User
from app.repositories.approvals import ApprovalRepository
from app.repositories.audit import AuditRepository
from app.repositories.executions import ExecutionRepository

logger = get_logger(__name__)


class ApprovalService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.approvals = ApprovalRepository(session)
        self.executions = ExecutionRepository(session)
        self.audit = AuditRepository(session)

    async def list(
        self,
        *,
        status: ApprovalStatus | None,
        limit: int,
        offset: int,
    ) -> tuple[list[ApprovalRequest], int]:
        return await self.approvals.list_paginated(status=status, limit=limit, offset=offset)

    async def get(self, approval_id: uuid.UUID) -> ApprovalRequest:
        approval = await self.approvals.get(approval_id)
        if approval is None:
            raise NotFoundError("Approval request not found")
        return approval

    async def stats(self) -> ApprovalStats:
        rows = (
            await self.session.execute(
                select(ApprovalRequest.status, func.count(ApprovalRequest.id)).group_by(ApprovalRequest.status)
            )
        ).all()
        counts = {
            (status.value if hasattr(status, "value") else str(status)): int(count) for status, count in rows
        }
        return ApprovalStats(
            pending=counts.get("pending", 0),
            approved=counts.get("approved", 0),
            rejected=counts.get("rejected", 0),
            expired=counts.get("expired", 0),
            executed=counts.get("executed", 0),
            failed=counts.get("failed", 0),
        )

    async def approve(
        self, approval_id: uuid.UUID, manager: User, reason: str | None = None
    ) -> ApprovalRequest:
        return await self._decide(approval_id, manager, approved=True, reason=reason)

    async def reject(
        self, approval_id: uuid.UUID, manager: User, reason: str | None = None
    ) -> ApprovalRequest:
        return await self._decide(approval_id, manager, approved=False, reason=reason)

    async def _decide(
        self,
        approval_id: uuid.UUID,
        manager: User,
        *,
        approved: bool,
        reason: str | None,
    ) -> ApprovalRequest:
        approval = await self.approvals.get_for_update(approval_id)
        if approval is None:
            raise NotFoundError("Approval request not found")
        if approval.status != ApprovalStatus.PENDING:
            raise ConflictError(f"Approval is already {approval.status.value}; it cannot be decided again")
        if is_expired(approval.expires_at):
            approval.status = ApprovalStatus.EXPIRED
            approval.decision_reason = "Approval expired before a decision was made"
            approval.decided_at = utcnow()
            await self.executions.set_status(
                approval.execution, ExecutionStatus.REJECTED, output_text="Approval expired before execution."
            )
            await self.audit.record(
                user_id=manager.id,
                action="approval.expired",
                resource_type="approval",
                resource_id=str(approval.id),
                details={"manager_id": str(manager.id)},
            )
            await self.session.commit()
            raise ConflictError("Approval has expired")

        execution = approval.execution
        approval.decided_by_id = manager.id
        approval.decision_reason = reason
        approval.decided_at = utcnow()
        APPROVALS.labels(action_type=approval.action_type, decision="approved" if approved else "rejected").inc()

        if not approved:
            approval.status = ApprovalStatus.REJECTED
            await self.executions.set_status(
                execution,
                ExecutionStatus.REJECTED,
                output_text=f"Rejected by {manager.full_name}. {reason or ''}".strip(),
            )
            await self.executions.add_event(
                execution_id=execution.id,
                event_type="completed",
                payload={"status": "rejected", "reason": reason},
            )
            await self.audit.record(
                user_id=manager.id,
                action="approval.rejected",
                resource_type="approval",
                resource_id=str(approval.id),
                details={"action_type": approval.action_type, "reason": reason},
            )
            await self.session.commit()
            return approval

        approval.status = ApprovalStatus.EXECUTING
        await self.session.commit()

        try:
            result = await resume_approval_run(
                approval_id=approval.id,
                approved=True,
                reason=reason or "Approved by manager",
                approved_by_id=manager.id,
            )
            action_results = self._extract_results(result)
            approval.status = ApprovalStatus.EXECUTED
            approval.executed_at = utcnow()
            approval.execution_result = action_results
            await self.executions.set_status(
                execution,
                ExecutionStatus.COMPLETED,
                output_text=self._execution_summary(approval, action_results),
            )
            await self.executions.add_event(
                execution_id=execution.id,
                event_type="completed",
                payload={"status": "executed", "action_type": approval.action_type, "result": action_results},
            )
            await self.audit.record(
                user_id=manager.id,
                action="approval.executed",
                resource_type="approval",
                resource_id=str(approval.id),
                details={"action_type": approval.action_type, "result": action_results},
            )
            await self.session.commit()
            logger.info(
                "approval_executed",
                approval_id=str(approval.id),
                action_type=approval.action_type,
                manager_id=str(manager.id),
            )
            return approval
        except Exception as exc:
            await self.session.rollback()
            approval = await self.approvals.get(approval_id)
            if approval is None:
                raise
            approval.status = ApprovalStatus.FAILED
            approval.execution_result = {"error": str(exc)}
            approval.executed_at = utcnow()
            execution = await self.session.get(AgentExecution, approval.execution_id)
            if execution is not None:
                await ExecutionRepository(self.session).set_status(
                    execution, ExecutionStatus.FAILED, error=str(exc)[:2000]
                )
                await ExecutionRepository(self.session).add_event(
                    execution_id=execution.id,
                    event_type="error",
                    payload={"error": str(exc)[:800], "approval_id": str(approval.id)},
                )
            await self.audit.record(
                user_id=manager.id,
                action="approval.execution_failed",
                resource_type="approval",
                resource_id=str(approval.id),
                status=AuditStatus.FAILURE,
                details={"error": str(exc)},
            )
            await self.session.commit()
            logger.error("approval_execution_failed", approval_id=str(approval.id), error=str(exc), exc_info=True)
            raise ConflictError(f"Approved action failed to execute: {exc}") from exc

    @staticmethod
    def _extract_results(result: dict[str, Any]) -> dict[str, Any]:
        payload = result.get("execution_result") if isinstance(result, dict) else None
        if isinstance(payload, dict):
            return payload
        if isinstance(payload, list):
            return {"applied": payload}
        return {"applied": result} if result else {}

    @staticmethod
    def _execution_summary(approval: ApprovalRequest, results: dict[str, Any]) -> str:
        return (
            f"Approved action executed: {approval.summary}. "
            f"Approval {approval.id} was applied successfully."
        )

    async def expire_pending(self, *, limit: int = 200) -> int:
        expired = await self.approvals.list_expired_pending(limit=limit)
        count = 0
        for approval in expired:
            if approval.status != ApprovalStatus.PENDING:
                continue
            approval.status = ApprovalStatus.EXPIRED
            approval.decision_reason = "Approval expired without a decision"
            approval.decided_at = utcnow()
            await self.executions.set_status(
                approval.execution,
                ExecutionStatus.REJECTED,
                output_text="Approval window expired before a manager decision.",
            )
            await self.audit.record(
                user_id=None,
                action="approval.expired",
                resource_type="approval",
                resource_id=str(approval.id),
                details={"action_type": approval.action_type},
            )
            count += 1
        await self.session.commit()
        return count


def ensure_pending(approval: ApprovalRequest) -> None:
    if approval.status != ApprovalStatus.PENDING:
        raise ConflictError("Approval has already been decided")
    if is_expired(approval.expires_at):
        raise PermissionDeniedError("Approval has expired")
