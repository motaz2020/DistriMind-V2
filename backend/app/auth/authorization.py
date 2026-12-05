"""Resource-scope resolution used by API endpoints and agent tools."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RoleName
from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.db.models.business import Retailer, SalesRepresentative
from app.db.models.identity import User
from app.repositories.business import AssignmentRepository, RetailerRepository, SalesRepresentativeRepository

NO_ACCESS_RETAILER_IDS: list[uuid.UUID] = []


async def resolve_retailer_scope(session: AsyncSession, user: User) -> list[uuid.UUID] | None:
    """Return None for unrestricted (manager) or the exact allowed retailer ids."""
    role = user.role.name
    if role == RoleName.MANAGER.value:
        return None
    if role == RoleName.RETAILER.value:
        retailer = await RetailerRepository(session).get_by_user_id(user.id)
        return [retailer.id] if retailer else NO_ACCESS_RETAILER_IDS
    if role == RoleName.SALES_REP.value:
        rep = await SalesRepresentativeRepository(session).get_by_user_id(user.id)
        if rep is None:
            return NO_ACCESS_RETAILER_IDS
        return await AssignmentRepository(session).retailer_ids_for_rep(rep.id)
    return NO_ACCESS_RETAILER_IDS


async def ensure_retailer_access(session: AsyncSession, user: User, retailer_id: uuid.UUID) -> Retailer:
    retailer = await RetailerRepository(session).get_with_assignments(retailer_id)
    if retailer is None:
        raise NotFoundError("Retailer not found")
    scope = await resolve_retailer_scope(session, user)
    if scope is not None and retailer.id not in scope:
        raise PermissionDeniedError("You do not have access to this retailer")
    return retailer


async def get_my_retailer(session: AsyncSession, user: User) -> Retailer:
    retailer = await RetailerRepository(session).get_by_user_id(user.id)
    if retailer is None:
        raise NotFoundError("No retailer profile is linked to this account")
    return retailer


async def get_my_sales_rep(session: AsyncSession, user: User) -> SalesRepresentative:
    rep = await SalesRepresentativeRepository(session).get_by_user_id(user.id)
    if rep is None:
        raise NotFoundError("No sales representative profile is linked to this account")
    return rep


def assert_manager(user: User) -> None:
    if user.role.name != RoleName.MANAGER.value:
        raise PermissionDeniedError("Only managers can perform this action")


def assert_manager_or_rep(user: User) -> None:
    if user.role.name not in {RoleName.MANAGER.value, RoleName.SALES_REP.value}:
        raise PermissionDeniedError("This action requires a manager or sales representative role")
