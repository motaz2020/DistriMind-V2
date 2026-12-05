"""Analytics service powering dashboard cards and charts (read-only)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.enums import ApprovalStatus, ExecutionStatus, OrderStatus
from app.db.models.agent import AgentExecution, ApprovalRequest
from app.db.models.business import Inventory, Order, Product, Retailer, SalesTransaction
from app.repositories.business import (
    AssignmentRepository,
    CatalogRepository,
    DeliveryRepository,
    SalesRepository,
)
from app.services.inventory_service import InventoryService


class AnalyticsService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.sales = SalesRepository(session)
        self.catalog = CatalogRepository(session)
        self.deliveries = DeliveryRepository(session)
        self.assignments = AssignmentRepository(session)

    async def overview(self, *, retailer_ids: Sequence[uuid.UUID] | None = None) -> dict[str, Any]:
        now = datetime.now(UTC)
        start_30 = now - timedelta(days=30)
        start_previous = now - timedelta(days=60)
        current = await self.sales.revenue_summary(start=start_30, end=now, retailer_ids=retailer_ids)
        previous = await self.sales.revenue_summary(start=start_previous, end=start_30, retailer_ids=retailer_ids)
        revenue_delta = (
            ((current["revenue"] - previous["revenue"]) / previous["revenue"] * 100)
            if previous["revenue"]
            else 0.0
        )
        products = await self._product_count()
        low_stock = await self._low_stock_count()
        pending_approvals = await self._pending_approvals()
        active_executions = await self._active_executions()
        return {
            "revenue_30d": float(current["revenue"]),
            "revenue_previous_30d": float(previous["revenue"]),
            "revenue_change_pct": round(float(revenue_delta), 1),
            "orders_30d": current["orders"],
            "units_30d": current["units"],
            "active_retailers_30d": current["active_retailers"],
            "product_count": products,
            "low_stock_positions": low_stock,
            "pending_approvals": pending_approvals,
            "active_executions": active_executions,
            "generated_at": now.isoformat(),
            "scope": "all" if retailer_ids is None else f"{len(retailer_ids)} retailer(s)",
        }

    async def _product_count(self) -> int:
        result = await self.session.execute(select(func.count(Product.id)).where(Product.is_active.is_(True)))
        return int(result.scalar_one())

    async def _low_stock_count(self) -> int:
        result = await self.session.execute(
            select(func.count(Inventory.id)).where(Inventory.quantity <= Inventory.reorder_point)
        )
        return int(result.scalar_one())

    async def _pending_approvals(self) -> int:
        result = await self.session.execute(
            select(func.count(ApprovalRequest.id)).where(ApprovalRequest.status == ApprovalStatus.PENDING)
        )
        return int(result.scalar_one())

    async def _active_executions(self) -> int:
        result = await self.session.execute(
            select(func.count(AgentExecution.id)).where(
                AgentExecution.status.in_([ExecutionStatus.PENDING, ExecutionStatus.RUNNING, ExecutionStatus.AWAITING_APPROVAL])
            )
        )
        return int(result.scalar_one())

    async def revenue_trend(
        self, *, months: int = 6, retailer_ids: Sequence[uuid.UUID] | None = None
    ) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        start = now - timedelta(days=max(1, months) * 31)
        rows = await self.sales.monthly_revenue(start=start, end=now, retailer_ids=retailer_ids)
        return [{**row, "revenue": float(row["revenue"])} for row in rows]

    async def top_products(
        self, *, days: int = 30, limit: int = 10, retailer_ids: Sequence[uuid.UUID] | None = None
    ) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        rows = await self.sales.product_totals(
            start=now - timedelta(days=days), end=now, retailer_ids=retailer_ids, limit=limit
        )
        return [{**row, "revenue": float(row["revenue"])} for row in rows]

    async def category_mix(
        self, *, days: int = 30, retailer_ids: Sequence[uuid.UUID] | None = None
    ) -> list[dict[str, Any]]:
        now = datetime.now(UTC)
        rows = await self.sales.sales_by_category(
            start=now - timedelta(days=days), end=now, retailer_ids=retailer_ids
        )
        return [{**row, "revenue": float(row["revenue"])} for row in rows]

    async def inventory_health(self, *, limit: int = 20) -> dict[str, Any]:
        analysis = await InventoryService(self.session, self.settings).analyse(top_n=limit, propose_reorders=False)
        return {
            "status_counts": analysis["status_counts"],
            "items": analysis["items"][:limit],
            "summary": analysis["summary"],
        }

    async def orders_summary(self, *, retailer_ids: Sequence[uuid.UUID] | None = None) -> dict[str, Any]:
        filters = []
        if retailer_ids is not None:
            filters.append(Order.retailer_id.in_(retailer_ids))
        rows = (
            await self.session.execute(
                select(Order.status, func.count(Order.id)).where(*filters).group_by(Order.status)
            )
        ).all()
        by_status = {(status.value if hasattr(status, "value") else str(status)): int(count) for status, count in rows}
        total = sum(by_status.values())
        return {"total": total, "by_status": by_status}

    async def recent_orders(
        self, *, retailer_ids: Sequence[uuid.UUID] | None = None, limit: int = 8
    ) -> list[dict[str, Any]]:
        filters = []
        if retailer_ids is not None:
            filters.append(Order.retailer_id.in_(retailer_ids))
        result = await self.session.execute(
            select(Order).where(*filters).order_by(Order.order_date.desc()).limit(limit)
        )
        orders = result.scalars().all()
        return [
            {
                "order_id": str(order.id),
                "order_number": order.order_number,
                "retailer": order.retailer.name if order.retailer else None,
                "status": order.status.value if hasattr(order.status, "value") else str(order.status),
                "order_date": order.order_date.isoformat(),
                "total_amount": float(order.total_amount),
            }
            for order in orders
        ]

    async def retailer_performance(self, *, limit: int = 10) -> list[dict[str, Any]]:
        since = datetime.now(UTC) - timedelta(days=90)
        result = await self.session.execute(
            select(
                Retailer.id,
                Retailer.name,
                Retailer.city,
                func.coalesce(func.sum(SalesTransaction.total_amount), 0).label("revenue"),
                func.coalesce(func.sum(SalesTransaction.quantity), 0).label("units"),
            )
            .join(SalesTransaction, SalesTransaction.retailer_id == Retailer.id, isouter=True)
            .where((SalesTransaction.sold_at >= since) | (SalesTransaction.id.is_(None)))
            .group_by(Retailer.id, Retailer.name, Retailer.city)
            .order_by(func.coalesce(func.sum(SalesTransaction.total_amount), 0).desc())
            .limit(limit)
        )
        return [
            {
                "retailer_id": str(row.id),
                "name": row.name,
                "city": row.city,
                "revenue_90d": float(row.revenue),
                "units_90d": int(row.units),
            }
            for row in result.all()
        ]
