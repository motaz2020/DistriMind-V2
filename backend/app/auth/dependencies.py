"""FastAPI authentication dependencies. Role information always comes from the DB."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import RoleName
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import ACCESS_TOKEN_TYPE, TokenError, decode_token
from app.db.models.identity import User
from app.db.session import get_db
from app.repositories.users import UserRepository

bearer_scheme = HTTPBearer(auto_error=False, description="JWT access token")


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing bearer token")
    try:
        payload = decode_token(credentials.credentials, ACCESS_TOKEN_TYPE)
    except TokenError as exc:
        raise AuthenticationError(str(exc)) from exc

    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("Invalid token subject") from exc

    user = await UserRepository(db).get_by_id(user_id)
    if user is None or not user.is_active:
        raise AuthenticationError("User is inactive or no longer exists")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: RoleName) -> Callable[..., User]:
    allowed = {role.value for role in roles}

    async def dependency(user: CurrentUser) -> User:
        if user.role.name not in allowed:
            raise PermissionDeniedError("Insufficient role privileges")
        return user

    return dependency


require_manager = require_roles(RoleName.MANAGER)
require_sales_rep = require_roles(RoleName.SALES_REP)
require_manager_or_rep = require_roles(RoleName.MANAGER, RoleName.SALES_REP)

ManagerUser = Annotated[User, Depends(require_manager)]
ManagerOrRepUser = Annotated[User, Depends(require_manager_or_rep)]


def client_metadata(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    return ip, (user_agent[:512] if user_agent else None)
