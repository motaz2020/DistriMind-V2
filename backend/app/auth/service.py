"""Authentication and account lifecycle use cases."""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.roles import ensure_roles
from app.auth.schemas import (
    AcceptInvitationRequest,
    InvitationCreateRequest,
    LoginRequest,
    SignupRequest,
)
from app.core.config import Settings, get_settings
from app.core.email import EmailService
from app.core.enums import AuditStatus, RoleName
from app.core.exceptions import AuthenticationError, ConflictError, NotFoundError, UnprocessableError
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)
from app.core.time import is_expired, utcnow
from app.db.models.business import Retailer, SalesRepresentative
from app.db.models.identity import User
from app.repositories.audit import AuditRepository
from app.repositories.business import RetailerRepository
from app.repositories.users import UserRepository
from app.services.geo import CITY_COORDINATES, jittered_coordinates

logger = get_logger(__name__)


@dataclass(slots=True)
class TokenBundle:
    access_token: str
    refresh_token: str
    expires_in: int
    refresh_expires_in: int
    user: User
    refresh_jti: str


class AuthService:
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
        self.users = UserRepository(session)
        self.retailers = RetailerRepository(session)
        self.audit = AuditRepository(session)
        self.email = email_service or EmailService(self.settings)
        self.ip_address = ip_address
        self.user_agent = user_agent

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

    @staticmethod
    def _unique_employee_code() -> str:
        return f"REP-{uuid.uuid4().hex[:6].upper()}"

    async def _issue_tokens(self, user: User) -> TokenBundle:
        role_name = user.role.name
        access_token, _, _ = create_access_token(str(user.id), role_name, self.settings)
        refresh_token, jti, refresh_expires = create_refresh_token(str(user.id), role_name, self.settings)
        await self.users.create_refresh_token(
            user_id=user.id,
            jti=jti,
            token_hash=hash_token(refresh_token),
            expires_at=refresh_expires,
            user_agent=self.user_agent,
            ip_address=self.ip_address,
        )
        return TokenBundle(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=self.settings.access_token_expire_minutes * 60,
            refresh_expires_in=self.settings.refresh_token_expire_days * 24 * 3600,
            user=user,
            refresh_jti=jti,
        )

    async def signup(self, payload: SignupRequest) -> TokenBundle:
        if payload.role != RoleName.RETAILER.value:
            raise UnprocessableError("Public registration can only create retailer accounts")
        existing = await self.users.get_by_email(payload.email)
        if existing:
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
            name=payload.retailer_name or payload.full_name,
            code=await self._unique_retailer_code(),
            contact_email=payload.email,
            phone=payload.phone,
            address=payload.address,
            city=payload.city if payload.city in CITY_COORDINATES else "Riyadh",
            latitude=lat,
            longitude=lon,
            credit_limit=Decimal("0"),
            is_active=True,
        )
        self.session.add(retailer)
        await self.session.flush()

        await self.audit.record(
            user_id=user.id,
            action="user.signup",
            resource_type="user",
            resource_id=str(user.id),
            details={"role": role.name, "retailer_id": str(retailer.id)},
        )
        bundle = await self._issue_tokens(user)
        await self.session.commit()
        logger.info("user_signed_up", user_id=str(user.id), role=role.name)
        return bundle

    async def login(self, payload: LoginRequest) -> TokenBundle:
        user = await self.users.get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.hashed_password):
            await self.audit.record(
                user_id=user.id if user else None,
                action="auth.login_failed",
                resource_type="user",
                resource_id=str(user.id) if user else None,
                status=AuditStatus.FAILURE,
                details={"email": payload.email.lower()},
            )
            await self.session.commit()
            raise AuthenticationError("Invalid email or password")
        if not user.is_active:
            raise AuthenticationError("Account is disabled")

        if needs_rehash(user.hashed_password):
            user.hashed_password = hash_password(payload.password)
        await self.users.touch_last_login(user)
        bundle = await self._issue_tokens(user)
        await self.audit.record(
            user_id=user.id,
            action="auth.login",
            resource_type="user",
            resource_id=str(user.id),
            details={"role": user.role.name},
        )
        await self.session.commit()
        return bundle

    async def refresh(self, refresh_token: str) -> TokenBundle:
        token_hash = hash_token(refresh_token)
        stored = await self.users.get_refresh_by_hash(token_hash)
        if stored is None:
            raise AuthenticationError("Invalid refresh token")
        if stored.revoked_at is not None:
            # Token reuse: revoke the whole family as a containment measure.
            await self.users.revoke_all_for_user(stored.user_id)
            await self.audit.record(
                user_id=stored.user_id,
                action="auth.refresh_reuse_detected",
                resource_type="refresh_token",
                resource_id=stored.jti,
                status=AuditStatus.FAILURE,
            )
            await self.session.commit()
            raise AuthenticationError("Refresh token has already been used")
        if is_expired(stored.expires_at):
            await self.users.revoke_refresh_token(stored)
            await self.session.commit()
            raise AuthenticationError("Refresh token has expired")
        if not stored.user.is_active:
            raise AuthenticationError("Account is disabled")

        bundle = await self._issue_tokens(stored.user)
        await self.users.revoke_refresh_token(stored, replaced_by_jti=bundle.refresh_jti)
        await self.audit.record(
            user_id=stored.user_id,
            action="auth.token_refreshed",
            resource_type="refresh_token",
            resource_id=bundle.refresh_jti,
        )
        await self.session.commit()
        return bundle

    async def logout(self, refresh_token: str) -> None:
        stored = await self.users.get_refresh_by_hash(hash_token(refresh_token))
        if stored is not None and stored.revoked_at is None:
            await self.users.revoke_refresh_token(stored)
            await self.audit.record(
                user_id=stored.user_id,
                action="auth.logout",
                resource_type="refresh_token",
                resource_id=stored.jti,
            )
            await self.session.commit()

    async def forgot_password(self, email: str) -> str | None:
        user = await self.users.get_by_email(email)
        if user is None or not user.is_active:
            return None
        await self.users.invalidate_password_resets(user.id)
        token = generate_opaque_token()
        await self.users.create_password_reset(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=utcnow() + timedelta(minutes=self.settings.password_reset_expire_minutes),
        )
        await self.email.send_password_reset(to=user.email, token=token)
        await self.audit.record(
            user_id=user.id,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
        )
        await self.session.commit()
        return token if self.settings.auth_expose_reset_token else None

    async def reset_password(self, token: str, new_password: str) -> None:
        stored = await self.users.get_password_reset_by_hash(hash_token(token))
        if stored is None:
            raise AuthenticationError("Invalid password reset token")
        if stored.used_at is not None:
            raise AuthenticationError("Password reset token has already been used")
        if is_expired(stored.expires_at):
            raise AuthenticationError("Password reset token has expired")

        user = stored.user
        user.hashed_password = hash_password(new_password)
        stored.used_at = utcnow()
        await self.users.revoke_all_for_user(user.id)
        await self.audit.record(
            user_id=user.id,
            action="auth.password_reset_completed",
            resource_type="user",
            resource_id=str(user.id),
        )
        await self.session.commit()

    async def create_invitation(self, payload: InvitationCreateRequest, invited_by: User) -> tuple[object, str]:
        existing = await self.users.get_by_email(payload.email)
        if existing:
            raise ConflictError("An account with this email already exists")
        try:
            role_name = RoleName(payload.role)
        except ValueError as exc:
            raise UnprocessableError("Invalid invitation role") from exc
        if role_name not in {RoleName.SALES_REP, RoleName.RETAILER}:
            raise UnprocessableError("Only sales representative and retailer accounts can be invited")
        role = await self._role(role_name)
        token = generate_opaque_token()
        invitation = await self.users.create_invitation(
            email=payload.email,
            role_id=role.id,
            token_hash=hash_token(token),
            invited_by_id=invited_by.id,
            expires_at=utcnow() + timedelta(hours=self.settings.invitation_expire_hours),
        )
        await self.email.send_invitation(to=payload.email, token=token, role=role.name)
        await self.audit.record(
            user_id=invited_by.id,
            action="user.invitation_created",
            resource_type="invitation",
            resource_id=str(invitation.id),
            details={"email": payload.email.lower(), "role": role.name},
        )
        await self.session.commit()
        return invitation, token

    async def accept_invitation(self, payload: AcceptInvitationRequest) -> TokenBundle:
        invitation = await self.users.get_invitation_by_hash(hash_token(payload.token))
        if invitation is None:
            raise AuthenticationError("Invalid invitation token")
        if invitation.accepted_at is not None:
            raise AuthenticationError("Invitation has already been accepted")
        if is_expired(invitation.expires_at):
            raise AuthenticationError("Invitation has expired")
        if await self.users.get_by_email(invitation.email):
            raise ConflictError("An account with this email already exists")

        role_name = RoleName(invitation.role.name)
        role = await self._role(role_name)
        user = await self.users.create(
            email=invitation.email,
            hashed_password=hash_password(payload.password),
            full_name=payload.full_name,
            role_id=role.id,
            is_active=True,
            is_verified=True,
        )

        if role_name == RoleName.RETAILER:
            lat, lon = jittered_coordinates(payload.city)
            retailer = Retailer(
                user_id=user.id,
                name=payload.retailer_name or payload.full_name,
                code=await self._unique_retailer_code(),
                contact_email=user.email,
                phone=payload.phone,
                address=payload.address,
                city=payload.city if payload.city in CITY_COORDINATES else "Riyadh",
                latitude=lat,
                longitude=lon,
                credit_limit=Decimal("0"),
                is_active=True,
            )
            self.session.add(retailer)
        elif role_name == RoleName.SALES_REP:
            rep = SalesRepresentative(
                user_id=user.id,
                employee_code=self._unique_employee_code(),
                full_name=payload.full_name,
                region=payload.region or payload.city,
                phone=payload.phone,
                is_active=True,
            )
            self.session.add(rep)

        invitation.accepted_at = utcnow()
        await self.session.flush()
        await self.audit.record(
            user_id=user.id,
            action="user.invitation_accepted",
            resource_type="invitation",
            resource_id=str(invitation.id),
            details={"role": role.name},
        )
        bundle = await self._issue_tokens(user)
        await self.session.commit()
        return bundle

    async def list_invitations(self, *, limit: int, offset: int):
        return await self.users.list_invitations(limit=limit, offset=offset)

    async def get_user(self, user_id: uuid.UUID) -> User:
        user = await self.users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user
