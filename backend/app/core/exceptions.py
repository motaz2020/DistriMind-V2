"""Application-level exceptions with stable machine-readable codes."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status_code = 500
    code = "internal_error"
    default_message = "An unexpected error occurred"

    def __init__(
        self,
        message: str | None = None,
        *,
        details: Any = None,
        status_code: int | None = None,
        code: str | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.details = details
        if status_code is not None:
            self.status_code = status_code
        if code is not None:
            self.code = code
        super().__init__(self.message)


class BadRequestError(AppError):
    status_code = 400
    code = "bad_request"
    default_message = "The request is invalid"


class AuthenticationError(AppError):
    status_code = 401
    code = "authentication_failed"
    default_message = "Invalid or expired authentication credentials"


class PermissionDeniedError(AppError):
    status_code = 403
    code = "permission_denied"
    default_message = "You do not have permission to perform this action"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"
    default_message = "The requested resource was not found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"
    default_message = "The resource is in a conflicting state"


class UnprocessableError(AppError):
    status_code = 422
    code = "unprocessable_entity"
    default_message = "The request could not be processed"


class RateLimitError(AppError):
    status_code = 429
    code = "rate_limited"
    default_message = "Too many requests"


class ExternalServiceError(AppError):
    status_code = 502
    code = "external_service_error"
    default_message = "An upstream service is unavailable"
