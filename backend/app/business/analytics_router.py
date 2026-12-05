"""Dashboard and analytics endpoints (read-only)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.authorization import resolve_retailer_scope
from app.auth.dependencies import CurrentUser
from app.db.session import get_db
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/dashboard")
async def dashboard(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    scope = await resolve_retailer_scope(db, user)
    service = AnalyticsService(db)
    return {
        "overview": await service.overview(retailer_ids=scope),
        "revenue_trend": await service.revenue_trend(months=6, retailer_ids=scope),
        "top_products": await service.top_products(days=30, limit=8, retailer_ids=scope),
        "category_mix": await service.category_mix(days=30, retailer_ids=scope),
        "inventory_health": await service.inventory_health(limit=12),
        "orders": await service.orders_summary(retailer_ids=scope),
        "recent_orders": await service.recent_orders(retailer_ids=scope, limit=8),
    }


@router.get("/overview")
async def overview(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, Any]:
    scope = await resolve_retailer_scope(db, user)
    return await AnalyticsService(db).overview(retailer_ids=scope)


@router.get("/revenue-trend")
async def revenue_trend(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    months: int = Query(default=6, ge=1, le=36),
) -> list[dict[str, Any]]:
    scope = await resolve_retailer_scope(db, user)
    return await AnalyticsService(db).revenue_trend(months=months, retailer_ids=scope)


@router.get("/top-products")
async def top_products(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
) -> list[dict[str, Any]]:
    scope = await resolve_retailer_scope(db, user)
    return await AnalyticsService(db).top_products(days=days, limit=limit, retailer_ids=scope)


@router.get("/retailer-performance")
async def retailer_performance(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=10, ge=1, le=50),
) -> list[dict[str, Any]]:
    return await AnalyticsService(db).retailer_performance(limit=limit)


@router.get("/inventory-health")
async def inventory_health(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    return await AnalyticsService(db).inventory_health(limit=limit)
