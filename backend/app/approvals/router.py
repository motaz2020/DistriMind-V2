"""Approval queue and decision endpoints (manager only)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.service import ApprovalService
from app.auth.dependencies import ManagerUser
from app.chat.schemas import ApprovalDecisionRequest, ApprovalOut, ApprovalStats
from app.core.enums import ApprovalStatus
from app.core.schemas import Page
from app.db.session import get_db

router = APIRouter(prefix="/approvals", tags=["Approvals (HITL)"])


@router.get("", response_model=Page[ApprovalOut])
async def list_approvals(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: ApprovalStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[ApprovalOut]:
    items, total = await ApprovalService(db).list(status=status_filter, limit=limit, offset=offset)
    return Page[ApprovalOut](
        items=[ApprovalOut.from_model(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/stats", response_model=ApprovalStats)
async def approval_stats(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalStats:
    return await ApprovalService(db).stats()


@router.get("/{approval_id}", response_model=ApprovalOut)
async def get_approval(
    approval_id: uuid.UUID,
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalOut:
    approval = await ApprovalService(db).get(approval_id)
    return ApprovalOut.from_model(approval)


@router.post("/{approval_id}/approve", response_model=ApprovalOut)
async def approve(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    manager: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalOut:
    approval = await ApprovalService(db).approve(approval_id, manager, payload.reason)
    return ApprovalOut.from_model(approval)


@router.post("/{approval_id}/reject", response_model=ApprovalOut)
async def reject(
    approval_id: uuid.UUID,
    payload: ApprovalDecisionRequest,
    manager: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ApprovalOut:
    approval = await ApprovalService(db).reject(approval_id, manager, payload.reason)
    return ApprovalOut.from_model(approval)
