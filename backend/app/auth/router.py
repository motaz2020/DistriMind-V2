"""Authentication API endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import CurrentUser, client_metadata
from app.auth.schemas import (
    AcceptInvitationRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    ResetPasswordRequest,
    SignupRequest,
    TokenPair,
    UserOut,
)
from app.auth.service import AuthService, TokenBundle
from app.core.schemas import MessageResponse
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _token_pair(bundle: TokenBundle) -> TokenPair:
    return TokenPair(
        access_token=bundle.access_token,
        refresh_token=bundle.refresh_token,
        expires_in=bundle.expires_in,
        refresh_expires_in=bundle.refresh_expires_in,
        user=UserOut.from_user(bundle.user),
    )


@router.post("/signup", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    ip, ua = client_metadata(request)
    bundle = await AuthService(db, ip_address=ip, user_agent=ua).signup(payload)
    return _token_pair(bundle)


@router.post("/login", response_model=TokenPair)
async def login(
    payload: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    ip, ua = client_metadata(request)
    bundle = await AuthService(db, ip_address=ip, user_agent=ua).login(payload)
    return _token_pair(bundle)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    payload: RefreshRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    ip, ua = client_metadata(request)
    bundle = await AuthService(db, ip_address=ip, user_agent=ua).refresh(payload.refresh_token)
    return _token_pair(bundle)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    payload: LogoutRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    ip, ua = client_metadata(request)
    await AuthService(db, ip_address=ip, user_agent=ua).logout(payload.refresh_token)
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=UserOut)
async def me(user: CurrentUser) -> UserOut:
    return UserOut.from_user(user)


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ForgotPasswordResponse:
    ip, ua = client_metadata(request)
    token = await AuthService(db, ip_address=ip, user_agent=ua).forgot_password(payload.email)
    return ForgotPasswordResponse(
        message="If the account exists, password reset instructions have been sent",
        reset_token=token,
    )


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MessageResponse:
    ip, ua = client_metadata(request)
    await AuthService(db, ip_address=ip, user_agent=ua).reset_password(payload.token, payload.new_password)
    return MessageResponse(message="Password has been reset; please sign in again")


@router.post("/accept-invitation", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
async def accept_invitation(
    payload: AcceptInvitationRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> TokenPair:
    ip, ua = client_metadata(request)
    bundle = await AuthService(db, ip_address=ip, user_agent=ua).accept_invitation(payload)
    return _token_pair(bundle)
