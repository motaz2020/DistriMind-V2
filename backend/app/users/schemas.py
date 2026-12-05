"""User administration response schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from app.auth.schemas import RetailerProfileOut, SalesRepProfileOut, UserOut
from app.core.schemas import APIModel


class SalesRepCreatedOut(APIModel):
    user: UserOut
    profile: SalesRepProfileOut


class RetailerCreatedOut(APIModel):
    user: UserOut
    profile: RetailerProfileOut


class AuditLogOut(APIModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str | None
    status: str
    ip_address: str | None
    user_agent: str | None
    details: dict[str, Any] | None
    created_at: datetime

    @classmethod
    def from_model(cls, log: Any) -> "AuditLogOut":
        return cls(
            id=log.id,
            user_id=log.user_id,
            action=log.action,
            resource_type=log.resource_type,
            resource_id=log.resource_id,
            status=log.status,
            ip_address=log.ip_address,
            user_agent=log.user_agent,
            details=log.details,
            created_at=log.created_at,
        )
