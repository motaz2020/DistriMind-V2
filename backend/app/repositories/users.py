"""Identity repository: users, roles, refresh/reset tokens and invitations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.db.models.identity import (
    PasswordResetToken,
    RefreshToken,
    Role,
    User,
    UserInvitation,
)
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(func.lower(User.email) == email.lower()))
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self.session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        email: str,
        hashed_password: str,
        full_name: str,
        role_id: int,
        is_active: bool = True,
        is_verified: bool = False,
    ) -> User:
        user = User(
            email=email.lower(),
            hashed_password=hashed_password,
            full_name=full_name,
            role_id=role_id,
            is_active=is_active,
            is_verified=is_verified,
        )
        return await self.add(user)

    async def list_paginated(
        self, *, role: str | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[User], int]:
        stmt = select(User).join(Role)
        count_stmt = select(func.count(User.id)).join(Role)
        if role:
            stmt = stmt.where(Role.name == role)
            count_stmt = count_stmt.where(Role.name == role)
        stmt = stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)
        users = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(count_stmt)).scalar_one())
        return users, total

    async def get_role(self, name: str) -> Role | None:
        result = await self.session.execute(select(Role).where(Role.name == name))
        return result.scalar_one_or_none()

    async def list_roles(self) -> list[Role]:
        return list((await self.session.execute(select(Role).order_by(Role.name))).scalars().all())

    async def touch_last_login(self, user: User) -> None:
        user.last_login_at = datetime.now(UTC)
        await self.session.flush()

    # --- Refresh tokens -----------------------------------------------------
    async def create_refresh_token(
        self,
        *,
        user_id: uuid.UUID,
        jti: str,
        token_hash: str,
        expires_at: datetime,
        user_agent: str | None,
        ip_address: str | None,
    ) -> RefreshToken:
        token = RefreshToken(
            user_id=user_id,
            jti=jti,
            token_hash=token_hash,
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
            created_at=datetime.now(UTC),
        )
        return await self.add(token)

    async def get_refresh_by_hash(self, token_hash: str) -> RefreshToken | None:
        result = await self.session.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .options(selectinload(RefreshToken.user).selectinload(User.role))
        )
        return result.scalar_one_or_none()

    async def revoke_refresh_token(self, token: RefreshToken, *, replaced_by_jti: str | None = None) -> None:
        token.revoked_at = datetime.now(UTC)
        token.replaced_by_jti = replaced_by_jti
        await self.session.flush()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(RefreshToken).where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        )
        now = datetime.now(UTC)
        tokens = result.scalars().all()
        for token in tokens:
            token.revoked_at = now
        await self.session.flush()
        return len(tokens)

    # --- Password reset -----------------------------------------------------
    async def create_password_reset(
        self, *, user_id: uuid.UUID, token_hash: str, expires_at: datetime
    ) -> PasswordResetToken:
        token = PasswordResetToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            created_at=datetime.now(UTC),
        )
        return await self.add(token)

    async def invalidate_password_resets(self, user_id: uuid.UUID) -> None:
        result = await self.session.execute(
            select(PasswordResetToken).where(
                PasswordResetToken.user_id == user_id, PasswordResetToken.used_at.is_(None)
            )
        )
        now = datetime.now(UTC)
        for token in result.scalars().all():
            token.used_at = now
        await self.session.flush()

    async def get_password_reset_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        result = await self.session.execute(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .options(selectinload(PasswordResetToken.user).selectinload(User.role))
        )
        return result.scalar_one_or_none()

    # --- Invitations --------------------------------------------------------
    async def create_invitation(
        self,
        *,
        email: str,
        role_id: int,
        token_hash: str,
        invited_by_id: uuid.UUID | None,
        expires_at: datetime,
    ) -> UserInvitation:
        invitation = UserInvitation(
            email=email.lower(),
            role_id=role_id,
            token_hash=token_hash,
            invited_by_id=invited_by_id,
            expires_at=expires_at,
            created_at=datetime.now(UTC),
        )
        return await self.add(invitation)

    async def get_invitation_by_hash(self, token_hash: str) -> UserInvitation | None:
        result = await self.session.execute(
            select(UserInvitation)
            .where(UserInvitation.token_hash == token_hash)
            .options(selectinload(UserInvitation.role))
        )
        return result.scalar_one_or_none()

    async def list_invitations(self, *, limit: int = 50, offset: int = 0) -> tuple[list[UserInvitation], int]:
        stmt = (
            select(UserInvitation)
            .options(selectinload(UserInvitation.role))
            .order_by(UserInvitation.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(UserInvitation.id)))).scalar_one())
        return items, total
