"""Shared API schemas: consistent pagination, errors and messages."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(APIModel):
    message: str


class ErrorDetail(APIModel):
    code: str
    message: str
    details: object | None = None


class ErrorEnvelope(APIModel):
    error: ErrorDetail


class PageMeta(APIModel):
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class Page(APIModel, Generic[T]):
    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)


class HealthStatus(APIModel):
    status: str
    checks: dict[str, str]
    version: str
