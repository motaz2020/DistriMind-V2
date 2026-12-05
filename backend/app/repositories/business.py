"""Business data-access repositories.

Complex analytics are expressed as bounded aggregate queries. Every retailer
scoped query accepts an explicit list of retailer ids derived from the caller's
authorization context; repositories never accept a user id and silently widen
scope.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import selectinload

from app.db.models.business import (
    Delivery,
    Inventory,
    Order,
    OrderItem,
    Product,
    ProductCategory,
    Retailer,
    RetailerAssignment,
    SalesRepresentative,
    SalesTransaction,
    Vehicle,
    Warehouse,
)
from app.repositories.base import BaseRepository


class CatalogRepository(BaseRepository[Product]):
    model = Product

    async def get_product(self, product_id: uuid.UUID) -> Product | None:
        result = await self.session.execute(select(Product).where(Product.id == product_id))
        return result.scalar_one_or_none()

    async def get_products(self, product_ids: Sequence[uuid.UUID]) -> list[Product]:
        if not product_ids:
            return []
        result = await self.session.execute(select(Product).where(Product.id.in_(product_ids)))
        return list(result.scalars().all())

    async def list_products(
        self,
        *,
        search: str | None = None,
        category_id: uuid.UUID | None = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Product], int]:
        filters = []
        if active_only:
            filters.append(Product.is_active.is_(True))
        if category_id:
            filters.append(Product.category_id == category_id)
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Product.name.ilike(term), Product.sku.ilike(term)))
        stmt = select(Product).where(*filters).order_by(Product.name).limit(limit).offset(offset)
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Product.id)).where(*filters))).scalar_one())
        return items, total

    async def list_categories(self) -> list[ProductCategory]:
        result = await self.session.execute(select(ProductCategory).order_by(ProductCategory.name))
        return list(result.scalars().all())

    async def list_warehouses(self, *, active_only: bool = True) -> list[Warehouse]:
        stmt = select(Warehouse)
        if active_only:
            stmt = stmt.where(Warehouse.is_active.is_(True))
        result = await self.session.execute(stmt.order_by(Warehouse.name))
        return list(result.scalars().all())


class InventoryRepository(BaseRepository[Inventory]):
    model = Inventory

    async def list_paginated(
        self,
        *,
        warehouse_id: uuid.UUID | None = None,
        low_stock_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[Inventory], int]:
        filters = []
        if warehouse_id:
            filters.append(Inventory.warehouse_id == warehouse_id)
        if low_stock_only:
            filters.append(Inventory.quantity <= Inventory.reorder_point)
        stmt = (
            select(Inventory)
            .where(*filters)
            .order_by(Inventory.quantity.asc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Inventory.id)).where(*filters))).scalar_one())
        return items, total

    async def list_for_products(self, product_ids: Sequence[uuid.UUID]) -> list[Inventory]:
        if not product_ids:
            return []
        result = await self.session.execute(select(Inventory).where(Inventory.product_id.in_(product_ids)))
        return list(result.scalars().all())

    async def get_many_for_update(self, inventory_ids: Sequence[uuid.UUID]) -> list[Inventory]:
        if not inventory_ids:
            return []
        result = await self.session.execute(
            select(Inventory).where(Inventory.id.in_(inventory_ids)).with_for_update()
        )
        return list(result.scalars().all())

    async def low_stock_by_scope(self, product_ids: Sequence[uuid.UUID]) -> list[Inventory]:
        if not product_ids:
            return []
        result = await self.session.execute(
            select(Inventory)
            .where(Inventory.product_id.in_(product_ids), Inventory.quantity <= Inventory.reorder_point)
            .order_by(Inventory.quantity.asc())
        )
        return list(result.scalars().all())


class RetailerRepository(BaseRepository[Retailer]):
    model = Retailer

    async def get_by_user_id(self, user_id: uuid.UUID) -> Retailer | None:
        result = await self.session.execute(select(Retailer).where(Retailer.user_id == user_id))
        return result.scalar_one_or_none()

    async def get_by_code(self, code: str) -> Retailer | None:
        result = await self.session.execute(select(Retailer).where(Retailer.code == code))
        return result.scalar_one_or_none()

    async def get_many(self, retailer_ids: Sequence[uuid.UUID]) -> list[Retailer]:
        if not retailer_ids:
            return []
        result = await self.session.execute(select(Retailer).where(Retailer.id.in_(retailer_ids)))
        return list(result.scalars().all())

    async def list_paginated(
        self,
        *,
        retailer_ids: Sequence[uuid.UUID] | None = None,
        search: str | None = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Retailer], int]:
        filters = []
        if active_only:
            filters.append(Retailer.is_active.is_(True))
        if retailer_ids is not None:
            filters.append(Retailer.id.in_(retailer_ids))
        if search:
            term = f"%{search.strip()}%"
            filters.append(or_(Retailer.name.ilike(term), Retailer.code.ilike(term), Retailer.city.ilike(term)))
        stmt = (
            select(Retailer)
            .where(*filters)
            .options(selectinload(Retailer.assignments))
            .order_by(Retailer.name)
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Retailer.id)).where(*filters))).scalar_one())
        return items, total

    async def get_with_assignments(self, retailer_id: uuid.UUID) -> Retailer | None:
        result = await self.session.execute(
            select(Retailer)
            .where(Retailer.id == retailer_id)
            .options(selectinload(Retailer.assignments))
        )
        return result.scalar_one_or_none()

    async def all_ids(self) -> list[uuid.UUID]:
        result = await self.session.execute(select(Retailer.id))
        return [row[0] for row in result.all()]


class SalesRepresentativeRepository(BaseRepository[SalesRepresentative]):
    model = SalesRepresentative

    async def get_by_user_id(self, user_id: uuid.UUID) -> SalesRepresentative | None:
        result = await self.session.execute(
            select(SalesRepresentative).where(SalesRepresentative.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def list_all(self) -> list[SalesRepresentative]:
        result = await self.session.execute(select(SalesRepresentative).order_by(SalesRepresentative.full_name))
        return list(result.scalars().all())

    async def get_by_employee_code(self, employee_code: str) -> SalesRepresentative | None:
        result = await self.session.execute(
            select(SalesRepresentative).where(SalesRepresentative.employee_code == employee_code)
        )
        return result.scalar_one_or_none()


class AssignmentRepository(BaseRepository[RetailerAssignment]):
    model = RetailerAssignment

    async def retailer_ids_for_rep(self, sales_rep_id: uuid.UUID, *, active_only: bool = True) -> list[uuid.UUID]:
        stmt = select(RetailerAssignment.retailer_id).where(RetailerAssignment.sales_rep_id == sales_rep_id)
        if active_only:
            stmt = stmt.where(RetailerAssignment.is_active.is_(True))
        result = await self.session.execute(stmt)
        return [row[0] for row in result.all()]

    async def list_for_rep(self, sales_rep_id: uuid.UUID) -> list[RetailerAssignment]:
        result = await self.session.execute(
            select(RetailerAssignment)
            .where(RetailerAssignment.sales_rep_id == sales_rep_id)
            .order_by(RetailerAssignment.assigned_at.desc())
        )
        return list(result.scalars().all())

    async def list_all(self, *, active_only: bool = True) -> list[RetailerAssignment]:
        stmt = select(RetailerAssignment)
        if active_only:
            stmt = stmt.where(RetailerAssignment.is_active.is_(True))
        result = await self.session.execute(stmt.order_by(RetailerAssignment.assigned_at.desc()))
        return list(result.scalars().all())

    async def get_pair(self, retailer_id: uuid.UUID, sales_rep_id: uuid.UUID) -> RetailerAssignment | None:
        result = await self.session.execute(
            select(RetailerAssignment).where(
                RetailerAssignment.retailer_id == retailer_id,
                RetailerAssignment.sales_rep_id == sales_rep_id,
            )
        )
        return result.scalar_one_or_none()

    async def deactivate_for_retailer(self, retailer_id: uuid.UUID) -> None:
        result = await self.session.execute(
            select(RetailerAssignment).where(
                RetailerAssignment.retailer_id == retailer_id, RetailerAssignment.is_active.is_(True)
            )
        )
        for assignment in result.scalars().all():
            assignment.is_active = False
        await self.session.flush()


class OrderRepository(BaseRepository[Order]):
    model = Order

    async def list_paginated(
        self,
        *,
        retailer_ids: Sequence[uuid.UUID] | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Order], int]:
        filters = []
        if retailer_ids is not None:
            filters.append(Order.retailer_id.in_(retailer_ids))
        stmt = (
            select(Order)
            .where(*filters)
            .options(
                selectinload(Order.items).selectinload(OrderItem.product).selectinload(Product.category),
                selectinload(Order.retailer),
            )
            .order_by(Order.order_date.desc(), Order.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Order.id)).where(*filters))).scalar_one())
        return items, total

    async def get_with_items(self, order_id: uuid.UUID) -> Order | None:
        result = await self.session.execute(
            select(Order)
            .where(Order.id == order_id)
            .options(selectinload(Order.items).selectinload(OrderItem.product), selectinload(Order.retailer))
        )
        return result.scalar_one_or_none()

    async def recent_for_retailer(self, retailer_id: uuid.UUID, limit: int = 10) -> list[Order]:
        result = await self.session.execute(
            select(Order)
            .where(Order.retailer_id == retailer_id)
            .order_by(Order.order_date.desc())
            .limit(limit)
        )
        return list(result.scalars().all())


class SalesRepository:
    def __init__(self, session: Any) -> None:
        self.session = session

    @staticmethod
    def _scope(stmt: Select[Any], retailer_ids: Sequence[uuid.UUID] | None) -> Select[Any]:
        if retailer_ids is not None:
            stmt = stmt.where(SalesTransaction.retailer_id.in_(retailer_ids))
        return stmt

    async def daily_product_series(
        self,
        *,
        product_ids: Sequence[uuid.UUID] | None,
        start: datetime,
        end: datetime,
        retailer_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[dict[str, Any]]:
        stmt = (
            select(
                func.date(SalesTransaction.sold_at).label("day"),
                SalesTransaction.product_id.label("product_id"),
                func.sum(SalesTransaction.quantity).label("quantity"),
                func.sum(SalesTransaction.total_amount).label("revenue"),
            )
            .where(SalesTransaction.sold_at >= start, SalesTransaction.sold_at < end)
            .group_by(func.date(SalesTransaction.sold_at), SalesTransaction.product_id)
            .order_by(func.date(SalesTransaction.sold_at))
        )
        if product_ids:
            stmt = stmt.where(SalesTransaction.product_id.in_(product_ids))
        stmt = self._scope(stmt, retailer_ids)
        rows = (await self.session.execute(stmt)).all()
        return [
            {
                "day": str(row.day),
                "product_id": str(row.product_id),
                "quantity": int(row.quantity or 0),
                "revenue": Decimal(row.revenue or 0),
            }
            for row in rows
        ]

    async def product_totals(
        self,
        *,
        start: datetime,
        end: datetime,
        retailer_ids: Sequence[uuid.UUID] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        stmt = (
            select(
                Product.id,
                Product.sku,
                Product.name,
                func.sum(SalesTransaction.quantity).label("units"),
                func.sum(SalesTransaction.total_amount).label("revenue"),
            )
            .join(Product, Product.id == SalesTransaction.product_id)
            .where(SalesTransaction.sold_at >= start, SalesTransaction.sold_at < end)
            .group_by(Product.id, Product.sku, Product.name)
            .order_by(func.sum(SalesTransaction.total_amount).desc())
            .limit(limit)
        )
        stmt = self._scope(stmt, retailer_ids)
        rows = (await self.session.execute(stmt)).all()
        return [
            {
                "product_id": str(row.id),
                "sku": row.sku,
                "name": row.name,
                "units": int(row.units or 0),
                "revenue": Decimal(row.revenue or 0),
            }
            for row in rows
        ]

    async def revenue_summary(
        self,
        *,
        start: datetime,
        end: datetime,
        retailer_ids: Sequence[uuid.UUID] | None = None,
    ) -> dict[str, Any]:
        stmt = select(
            func.coalesce(func.sum(SalesTransaction.total_amount), 0),
            func.coalesce(func.sum(SalesTransaction.quantity), 0),
            func.count(func.distinct(SalesTransaction.order_id)),
            func.count(func.distinct(SalesTransaction.retailer_id)),
        ).where(SalesTransaction.sold_at >= start, SalesTransaction.sold_at < end)
        stmt = self._scope(stmt, retailer_ids)
        revenue, units, orders, retailers = (await self.session.execute(stmt)).one()
        return {
            "revenue": Decimal(revenue or 0),
            "units": int(units or 0),
            "orders": int(orders or 0),
            "active_retailers": int(retailers or 0),
        }

    async def monthly_revenue(
        self,
        *,
        start: datetime,
        end: datetime,
        retailer_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[dict[str, Any]]:
        stmt = select(SalesTransaction.sold_at, SalesTransaction.total_amount).where(
            SalesTransaction.sold_at >= start, SalesTransaction.sold_at < end
        )
        stmt = self._scope(stmt, retailer_ids)
        rows = (await self.session.execute(stmt)).all()
        buckets: dict[str, dict[str, Any]] = {}
        for sold_at, amount in rows:
            key = sold_at.strftime("%Y-%m")
            bucket = buckets.setdefault(key, {"month": key, "revenue": Decimal("0"), "transactions": 0})
            bucket["revenue"] += Decimal(amount or 0)
            bucket["transactions"] += 1
        return sorted(buckets.values(), key=lambda item: item["month"])

    async def sales_by_category(
        self,
        *,
        start: datetime,
        end: datetime,
        retailer_ids: Sequence[uuid.UUID] | None = None,
    ) -> list[dict[str, Any]]:
        stmt = (
            select(
                ProductCategory.name,
                func.sum(SalesTransaction.total_amount).label("revenue"),
                func.sum(SalesTransaction.quantity).label("units"),
            )
            .join(Product, Product.id == SalesTransaction.product_id)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .where(SalesTransaction.sold_at >= start, SalesTransaction.sold_at < end)
            .group_by(ProductCategory.name)
            .order_by(func.sum(SalesTransaction.total_amount).desc())
        )
        stmt = self._scope(stmt, retailer_ids)
        rows = (await self.session.execute(stmt)).all()
        return [
            {"category": row.name, "revenue": Decimal(row.revenue or 0), "units": int(row.units or 0)}
            for row in rows
        ]


class DeliveryRepository(BaseRepository[Delivery]):
    model = Delivery

    async def list_for_routing(self, planned_date: date, *, statuses: Sequence[Any] | None = None) -> list[Delivery]:
        stmt = (
            select(Delivery)
            .where(Delivery.planned_date == planned_date)
            .options(
                selectinload(Delivery.vehicle),
                selectinload(Delivery.order).selectinload(Order.retailer),
                selectinload(Delivery.order).selectinload(Order.items),
            )
            .order_by(Delivery.created_at)
        )
        if statuses:
            stmt = stmt.where(Delivery.status.in_(statuses))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_paginated(self, *, limit: int = 50, offset: int = 0) -> tuple[list[Delivery], int]:
        stmt = (
            select(Delivery)
            .options(selectinload(Delivery.order), selectinload(Delivery.vehicle))
            .order_by(Delivery.planned_date.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        total = int((await self.session.execute(select(func.count(Delivery.id)))).scalar_one())
        return items, total


class VehicleRepository(BaseRepository[Vehicle]):
    model = Vehicle

    async def list_active(self) -> list[Vehicle]:
        result = await self.session.execute(
            select(Vehicle).where(Vehicle.is_active.is_(True)).order_by(Vehicle.code)
        )
        return list(result.scalars().all())
