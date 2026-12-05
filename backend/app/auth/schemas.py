"""Authentication and account-management API schemas."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.core.schemas import APIModel
from app.db.models.identity import UserInvitation
from app.db.models.identity import User as UserModel


def validate_password_strength(value: str) -> str:
    if len(value) < 10:
        raise ValueError("Password must contain at least 10 characters")
    if len(value) > 128:
        raise ValueError("Password must be at most 128 characters")
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("Password must contain at least one letter and one digit")
    return value


class SignupRequest(APIModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=150)
    # Public registration can never create privileged accounts.
    role: Literal["retailer"] = "retailer"
    retailer_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    city: str = Field(default="Riyadh", max_length=100)
    address: str | None = Field(default=None, max_length=300)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password_strength(value)


class LoginRequest(APIModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(APIModel):
    refresh_token: str = Field(min_length=10)


class LogoutRequest(APIModel):
    refresh_token: str = Field(min_length=10)


class ForgotPasswordRequest(APIModel):
    email: EmailStr


class ForgotPasswordResponse(APIModel):
    message: str
    reset_token: str | None = None


class ResetPasswordRequest(APIModel):
    token: str = Field(min_length=10)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password_strength(value)


class UserOut(APIModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    is_verified: bool
    created_at: datetime

    @classmethod
    def from_user(cls, user: UserModel) -> "UserOut":
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role.name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            created_at=user.created_at,
        )


class TokenPair(APIModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_in: int
    user: UserOut


class RetailerProfileOut(APIModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    code: str
    contact_email: str | None
    phone: str | None
    address: str | None
    city: str
    credit_limit: Decimal
    is_active: bool


class SalesRepProfileOut(APIModel):
    id: uuid.UUID
    user_id: uuid.UUID
    employee_code: str
    full_name: str
    region: str
    phone: str | None
    is_active: bool


class InvitationCreateRequest(APIModel):
    email: EmailStr
    role: Literal["sales_rep", "retailer"]
    full_name: str | None = Field(default=None, max_length=150)
    region: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)


class InvitationOut(APIModel):
    id: uuid.UUID
    email: EmailStr
    role: str
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime
    invitation_token: str | None = None

    @classmethod
    def from_model(cls, invitation: UserInvitation, token: str | None = None) -> "InvitationOut":
        return cls(
            id=invitation.id,
            email=invitation.email,
            role=invitation.role.name,
            expires_at=invitation.expires_at,
            accepted_at=invitation.accepted_at,
            created_at=invitation.created_at,
            invitation_token=token,
        )


class AcceptInvitationRequest(APIModel):
    token: str = Field(min_length=10)
    full_name: str = Field(min_length=2, max_length=150)
    password: str
    phone: str | None = Field(default=None, max_length=40)
    city: str = Field(default="Riyadh", max_length=100)
    address: str | None = Field(default=None, max_length=300)
    retailer_name: str | None = Field(default=None, max_length=200)
    region: str | None = Field(default=None, max_length=100)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password_strength(value)


class SalesRepCreateRequest(APIModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=150)
    region: str = Field(min_length=2, max_length=100)
    phone: str | None = Field(default=None, max_length=40)
    employee_code: str | None = Field(default=None, max_length=32)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password_strength(value)


class RetailerCreateRequest(APIModel):
    email: EmailStr
    password: str
    full_name: str = Field(min_length=2, max_length=150)
    retailer_name: str = Field(min_length=2, max_length=200)
    city: str = Field(default="Riyadh", max_length=100)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=300)
    credit_limit: Decimal = Field(default=Decimal("0"), ge=0)

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        return validate_password_strength(value)


class AssignmentCreateRequest(APIModel):
    retailer_id: uuid.UUID
    sales_rep_id: uuid.UUID


class AssignmentOut(APIModel):
    id: uuid.UUID
    retailer_id: uuid.UUID
    sales_rep_id: uuid.UUID
    assigned_at: datetime
    is_active: bool
