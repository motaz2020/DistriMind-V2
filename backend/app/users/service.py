"""Manager-facing user, retailer assignment and audit use cases."""

from __future__ import annotations

import secrets
import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.roles import ensure_roles
from app.auth.schemas import AssignmentCreateRequest, RetailerCreateRequest, SalesRepCreateRequest
from app.core.config import Settings, get_settings
from app.core.email import EmailService
from app.core.enums import RoleName
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.security import hash_password
from app.core.time import utcnow
from app.db.models.business import Retailer, RetailerAssignment, SalesRepresentative
from app.db.models.identity import User
from app.repositories.audit import AuditRepository
from app.repositories.business import (
    AssignmentRepository,
    RetailerRepository,
    SalesRepresentativeRepository,
)
from app.repositories.users import UserRepository
from app.services.geo import CITY_COORDINATES, jittered_coordinates

logger = get_logger(__name__)


class UserAdminService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings | None = None,
        email_service: EmailService | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.email = email_service or EmailService(self.settings)
        self.ip_address = ip_address
        self.user_agent = user_agent
        self.users = UserRepository(session)
        self.retailers = RetailerRepository(session)
        self.reps = SalesRepresentativeRepository(session)
        self.assignments = AssignmentRepository(session)
        self.audit = AuditRepository(session)

    async def _role(self, name: RoleName):
        role = await self.users.get_role(name.value)
        if role is None:
            await ensure_roles(self.session)
            role = await self.users.get_role(name.value)
        if role is None:
            raise RuntimeError(f"Role {name.value} is not provisioned")
        return role

    async def _unique_retailer_code(self) -> str:
        for _ in range(20):
            code = f"RET-{secrets.token_hex(3).upper()}"
            if await self.retailers.get_by_code(code) is None:
                return code
        raise RuntimeError("Could not allocate a unique retailer code")

    async def _unique_employee_code(self) -> str:
        for _ in range(20):
            code = f"REP-{uuid.uuid4().hex[:6].upper()}"
            if await self.reps.get_by_employee_code(code) is None:
                return code
        raise RuntimeError("Could not allocate a unique employee code")

    async def create_sales_rep(
        self, payload: SalesRepCreateRequest, actor: User
    ) -> tuple[User, SalesRepresentative]:
        if await self.users.get_by_email(payload.email):
            raise ConflictError("An account with this email already exists")
        role = await self._role(RoleName.SALES_REP)
        employee_code = payload.employee_code or await self._unique_employee_code()
        if await self.reps.get_by_employee_code(employee_code):
            raise ConflictError("Employee code already exists")
        user = await self.users.create(
            email=payload.email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            role_id=role.id,
            is_active=True,
            is_verified=True,
        )
        rep = SalesRepresentative(
            user_id=user.id,
            employee_code=employee_code,
            full_name=payload.full_name,
            region=payload.region,
            phone=payload.phone,
            is_active=True,
        )
        self.session.add(rep)
        await self.session.flush()
        await self.audit.record(
            user_id=actor.id,
            action="user.sales_rep_created",
            resource_type="sales_representative",
            resource_id=str(rep.id),
            ip_address=self.ip_address,
            user_agent=self.user_agent,
            details={"user_id": str(user.id), "employee_code": employee_code},
        )
        await self.session.commit()
        return user, rep

    async def create_retailer(
        self, payload: RetailerCreateRequest, actor: User
    ) -> tuple[User, Retailer]:
        if await self.users.get_by_email(payload.email):
            raise ConflictError("An account with this email already exists")
        role = await self._role(RoleName.RETAILER)
        user = await self.users.create(
            email=payload.email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            role_id=role.id,
            is_active=True,
            is_verified=True,
        )
        lat, lon = jittered_coordinates(payload.city)
        retailer = Retailer(
            user_id=user.id,
            name=payload.retailer_name,
            code=await self._unique_retailer_code(),
            contact_email=payload.email,
            phone=payload.phone,
            address=payload.address,
            city=payload.city if payload.city in CITY_COORDINATES else "Riyadh",
            latitude=lat,
            longitude=lon,
            credit_limit=payload.credit_limit if payload.credit_limit else Decimal("0"),
            is_active=True,
        )
        self.session.add(retailer)
        await self.session.flush()
        await self.audit.record(
            user_id=actor.id,
            action="user.retailer_created",
            resource_type="retailer",
            resource_id=str(retailer.id),
            ip_address=self.ip_address,
            user_agent=self.user_agent,
            details={"user_id": str(user.id), "code": retailer.code},
        )
        await self.session.commit()
        return user, retailer

    async def assign_retailer(self, payload: AssignmentCreateRequest, actor: User) -> RetailerAssignment:
        retailer = await self.retailers.get(payload.retailer_id)
        if retailer is None:
            raise NotFoundError("Retailer not found")
        rep = await self.reps.get(payload.sales_rep_id)
        if rep is None or not rep.is_active:
            raise NotFoundError("Sales representative not found or inactive")

        await self.assignments.deactivate_for_retailer(retailer.id)
        existing = await self.assignments.get_pair(retailer.id, rep.id)
        if existing is not None:
            existing.is_active = True
            existing.assigned_at = utcnow()
            assignment = existing
            await self.session.flush()
        else:
            assignment = RetailerAssignment(
                retailer_id=retailer.id,
                sales_rep_id=rep.id,
                assigned_at=utcnow(),
                is_active=True,
            )
            self.session.add(assignment)
            await self.session.flush()

        await self.audit.record(
            user_id=actor.id,
            action="retailer.assigned",
            resource_type="retailer_assignment",
            resource_id=str(assignment.id),
            ip_address=self.ip_address,
            user_agent=self.user_agent,
            details={"retailer_id": str(retailer.id), "sales_rep_id": str(rep.id)},
        )
        await self.session.commit()
        return assignment

    async def list_users(self, *, role: str | None, limit: int, offset: int):
        return await self.users.list_paginated(role=role, limit=limit, offset=offset)

    async def list_retailers(self, *, scope: list[uuid.UUID] | None, limit: int, offset: int):
        return await self.retailers.list_paginated(retailer_ids=scope, limit=limit, offset=offset)

    async def list_sales_reps(self) -> list[SalesRepresentative]:
        return await self.reps.list_all()

    async def list_assignments(self, *, sales_rep_id: uuid.UUID | None = None):
        if sales_rep_id:
            return await self.assignments.list_for_rep(sales_rep_id)
        return await self.assignments.list_all()

    async def list_audit_logs(self, *, action: str | None, limit: int, offset: int):
        return await self.audit.list_paginated(action=action, limit=limit, offset=offset)
