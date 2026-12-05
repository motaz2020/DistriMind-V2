"""Versioned API router aggregating every feature router."""

from __future__ import annotations

from fastapi import APIRouter

from app.approvals.router import router as approvals_router
from app.auth.router import router as auth_router
from app.business.analytics_router import router as analytics_router
from app.business.router import router as business_router
from app.chat.router import executions_router, router as chat_router
from app.users.router import router as users_router
from app.workers.router import router as jobs_router

api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(chat_router)
api_router.include_router(executions_router)
api_router.include_router(approvals_router)
api_router.include_router(business_router)
api_router.include_router(analytics_router)
api_router.include_router(jobs_router)
