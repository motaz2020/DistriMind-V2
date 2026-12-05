"""Canonical role definitions and idempotent role seeding."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RoleName
from app.db.models.identity import Role

ROLE_DESCRIPTIONS: dict[RoleName, str] = {
    RoleName.MANAGER: "Full business access, approvals, user and assignment management",
    RoleName.SALES_REP: "Scoped access to assigned retailers, orders, sales and permitted agents",
    RoleName.RETAILER: "Self-service access to own profile, orders, catalogue and retailer agent",
}


async def ensure_roles(session: AsyncSession) -> dict[str, Role]:
    existing = {role.name: role for role in (await session.execute(select(Role))).scalars().all()}
    for role_name, description in ROLE_DESCRIPTIONS.items():
        if role_name.value not in existing:
            role = Role(name=role_name.value, description=description)
            session.add(role)
            existing[role_name.value] = role
    await session.flush()
    return existing
