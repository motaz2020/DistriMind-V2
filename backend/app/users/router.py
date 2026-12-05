"""User administration, assignment and audit endpoints (RBAC enforced)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.authorization import get_my_sales_rep, resolve_retailer_scope
from app.auth.dependencies import CurrentUser, ManagerUser, client_metadata
from app.auth.schemas import (
    AssignmentCreateRequest,
    AssignmentOut,
    InvitationCreateRequest,
    InvitationOut,
    RetailerCreateRequest,
    RetailerProfileOut,
    SalesRepCreateRequest,
    SalesRepProfileOut,
    UserOut,
)
from app.auth.service import AuthService
from app.core.config import get_settings
from app.core.enums import RoleName
from app.core.schemas import Page
from app.db.session import get_db
from app.users.schemas import AuditLogOut, RetailerCreatedOut, SalesRepCreatedOut
from app.users.service import UserAdminService

router = APIRouter(prefix="/users", tags=["Users & Administration"])


@router.get("", response_model=Page[UserOut])
async def list_users(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    role: str | None = Query(default=None, pattern="^(manager|sales_rep|retailer)$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[UserOut]:
    users, total = await UserAdminService(db).list_users(role=role, limit=limit, offset=offset)
    return Page[UserOut](items=[UserOut.from_user(u) for u in users], total=total, limit=limit, offset=offset)


@router.post("/sales-reps", response_model=SalesRepCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_sales_rep(
    payload: SalesRepCreateRequest,
    actor: ManagerUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SalesRepCreatedOut:
    ip, ua = client_metadata(request)
    user, rep = await UserAdminService(db, ip_address=ip, user_agent=ua).create_sales_rep(payload, actor)
    return SalesRepCreatedOut(
        user=UserOut.from_user(user),
        profile=SalesRepProfileOut.model_validate(rep),
    )


@router.post("/retailers", response_model=RetailerCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_retailer(
    payload: RetailerCreateRequest,
    actor: ManagerUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RetailerCreatedOut:
    ip, ua = client_metadata(request)
    user, retailer = await UserAdminService(db, ip_address=ip, user_agent=ua).create_retailer(payload, actor)
    return RetailerCreatedOut(
        user=UserOut.from_user(user),
        profile=RetailerProfileOut.model_validate(retailer),
    )


@router.get("/retailers", response_model=Page[RetailerProfileOut])
async def list_retailers(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[RetailerProfileOut]:
    scope = await resolve_retailer_scope(db, user)
    retailers, total = await UserAdminService(db).list_retailers(scope=scope, limit=limit, offset=offset)
    return Page[RetailerProfileOut](
        items=[RetailerProfileOut.model_validate(r) for r in retailers],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/sales-reps", response_model=list[SalesRepProfileOut])
async def list_sales_reps(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SalesRepProfileOut]:
    reps = await UserAdminService(db).list_sales_reps()
    return [SalesRepProfileOut.model_validate(r) for r in reps]


@router.post("/assignments", response_model=AssignmentOut, status_code=status.HTTP_201_CREATED)
async def create_assignment(
    payload: AssignmentCreateRequest,
    actor: ManagerUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AssignmentOut:
    ip, ua = client_metadata(request)
    assignment = await UserAdminService(db, ip_address=ip, user_agent=ua).assign_retailer(payload, actor)
    return AssignmentOut.model_validate(assignment)


@router.get("/assignments", response_model=list[AssignmentOut])
async def list_assignments(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[AssignmentOut]:
    rep_id = None
    if user.role.name == RoleName.SALES_REP.value:
        rep = await get_my_sales_rep(db, user)
        rep_id = rep.id
    elif user.role.name != RoleName.MANAGER.value:
        return []
    assignments = await UserAdminService(db).list_assignments(sales_rep_id=rep_id)
    return [AssignmentOut.model_validate(a) for a in assignments]


@router.post("/invitations", response_model=InvitationOut, status_code=status.HTTP_201_CREATED)
async def create_invitation(
    payload: InvitationCreateRequest,
    actor: ManagerUser,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvitationOut:
    ip, ua = client_metadata(request)
    invitation, token = await AuthService(db, ip_address=ip, user_agent=ua).create_invitation(payload, actor)
    show_token = token if get_settings().auth_expose_reset_token else None
    return InvitationOut.from_model(invitation, token=show_token)


@router.get("/invitations", response_model=Page[InvitationOut])
async def list_invitations(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[InvitationOut]:
    invitations, total = await AuthService(db).list_invitations(limit=limit, offset=offset)
    return Page[InvitationOut](
        items=[InvitationOut.from_model(i) for i in invitations],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/audit-logs", response_model=Page[AuditLogOut])
async def list_audit_logs(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    action: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[AuditLogOut]:
    logs, total = await UserAdminService(db).list_audit_logs(action=action, limit=limit, offset=offset)
    return Page[AuditLogOut](
        items=[AuditLogOut.from_model(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
    )
