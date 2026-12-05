"""Read-oriented business API: catalogue, inventory, orders, sales, deliveries.

All endpoints resolve an explicit retailer scope from the caller's role and pass
it to repositories. Write operations that change business state live behind the
approval workflow; these endpoints expose status transitions that managers own
directly (e.g. marking a delivery delivered).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.authorization import ensure_retailer_access, resolve_retailer_scope
from app.auth.dependencies import CurrentUser, ManagerUser
from app.business.schemas import (
    CategoryOut,
    DeliveryOut,
    InventoryOut,
    OrderOut,
    ProductOut,
    RetailerOut,
    SalesPoint,
    VehicleOut,
    WarehouseOut,
)
from app.core.schemas import Page
from app.db.models.business import Delivery, Inventory, Retailer, SalesTransaction, Warehouse
from app.db.models.identity import User
from app.db.session import get_db
from app.repositories.business import (
    CatalogRepository,
    DeliveryRepository,
    InventoryRepository,
    OrderRepository,
    RetailerRepository,
    SalesRepository,
    VehicleRepository,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/business", tags=["Business Data"])


@router.get("/products", response_model=Page[ProductOut])
async def list_products(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(default=None, max_length=100),
    category_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[ProductOut]:
    _ = user
    products, total = await CatalogRepository(db).list_products(
        search=search, category_id=category_id, limit=limit, offset=offset
    )
    return Page[ProductOut](
        items=[ProductOut.from_model(product) for product in products],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CategoryOut]:
    categories = await CatalogRepository(db).list_categories()
    return [CategoryOut.model_validate(category) for category in categories]


@router.get("/warehouses", response_model=list[WarehouseOut])
async def list_warehouses(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[WarehouseOut]:
    warehouses = await CatalogRepository(db).list_warehouses()
    return [WarehouseOut.model_validate(warehouse) for warehouse in warehouses]


@router.get("/inventory", response_model=Page[InventoryOut])
async def list_inventory(
    _: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    warehouse_id: uuid.UUID | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[InventoryOut]:
    items, total = await InventoryRepository(db).list_paginated(
        warehouse_id=warehouse_id, low_stock_only=low_stock_only, limit=limit, offset=offset
    )
    return Page[InventoryOut](
        items=[InventoryOut.from_model(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/retailers", response_model=Page[RetailerOut])
async def list_retailers(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    search: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[RetailerOut]:
    scope = await resolve_retailer_scope(db, user)
    retailers, total = await RetailerRepository(db).list_paginated(
        retailer_ids=scope, search=search, limit=limit, offset=offset
    )
    return Page[RetailerOut](
        items=[RetailerOut.from_model(retailer) for retailer in retailers],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/retailers/{retailer_id}", response_model=RetailerOut)
async def get_retailer(
    retailer_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RetailerOut:
    retailer = await ensure_retailer_access(db, user, retailer_id)
    return RetailerOut.from_model(retailer)


@router.get("/orders", response_model=Page[OrderOut])
async def list_orders(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[OrderOut]:
    scope = await resolve_retailer_scope(db, user)
    orders, total = await OrderRepository(db).list_paginated(retailer_ids=scope, limit=limit, offset=offset)
    return Page[OrderOut](
        items=[OrderOut.from_model(order) for order in orders],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: uuid.UUID,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> OrderOut:
    order = await OrderRepository(db).get_with_items(order_id)
    if order is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Order not found")
    await ensure_retailer_access(db, user, order.retailer_id)
    return OrderOut.from_model(order)


@router.get("/sales/trend", response_model=list[SalesPoint])
async def sales_trend(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    months: int = Query(default=6, ge=1, le=36),
) -> list[SalesPoint]:
    scope = await resolve_retailer_scope(db, user)
    data = await AnalyticsService(db).revenue_trend(months=months, retailer_ids=scope)
    return [SalesPoint(month=row["month"], revenue=row["revenue"], transactions=row["transactions"]) for row in data]


@router.get("/sales/top-products")
async def top_products(
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
) -> list[dict[str, Any]]:
    scope = await resolve_retailer_scope(db, user)
    return await AnalyticsService(db).top_products(days=days, limit=limit, retailer_ids=scope)


@router.get("/deliveries", response_model=Page[DeliveryOut])
async def list_deliveries(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> Page[DeliveryOut]:
    deliveries, total = await DeliveryRepository(db).list_paginated(limit=limit, offset=offset)
    return Page[DeliveryOut](
        items=[DeliveryOut.from_model(delivery) for delivery in deliveries],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/deliveries/{delivery_id}/deliver", response_model=DeliveryOut)
async def mark_delivered(
    delivery_id: uuid.UUID,
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DeliveryOut:
    from app.core.enums import AuditStatus, DeliveryStatus
    from app.core.exceptions import NotFoundError
    from app.repositories.audit import AuditRepository

    delivery = await db.get(Delivery, delivery_id)
    if delivery is None:
        raise NotFoundError("Delivery not found")
    delivery.status = DeliveryStatus.DELIVERED
    if delivery.order is not None:
        from app.core.enums import OrderStatus

        delivery.order.status = OrderStatus.DELIVERED
    await AuditRepository(db).record(
        user_id=_.id,
        action="delivery.delivered",
        resource_type="delivery",
        resource_id=str(delivery.id),
        status=AuditStatus.SUCCESS,
    )
    await db.commit()
    return DeliveryOut.from_model(delivery)


@router.get("/vehicles", response_model=list[VehicleOut])
async def list_vehicles(
    _: ManagerUser,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[VehicleOut]:
    vehicles = await VehicleRepository(db).list_active()
    return [VehicleOut.model_validate(vehicle) for vehicle in vehicles]
