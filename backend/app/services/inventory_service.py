"""Deterministic inventory policy engine.

Inventory decisions are pure business rules (no LLM): reorder points derived from
demand and lead time, safety stock from a service level z-score, ABC/XYZ style
classification and stock ageing. Replenishment is a proposal applied through an
approval, never a silent mutation.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.models.business import Inventory, Product, SalesTransaction, Warehouse
from app.repositories.business import CatalogRepository, InventoryRepository

logger = get_logger(__name__)


class InventoryService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.catalog = CatalogRepository(session)
        self.inventory = InventoryRepository(session)

    async def _demand_stats(self, product_ids: Sequence[uuid.UUID], days: int = 90) -> dict[uuid.UUID, dict[str, float]]:
        if not product_ids:
            return {}
        since = datetime.now(UTC) - timedelta(days=days)
        result = await self.session.execute(
            select(
                SalesTransaction.product_id,
                SalesTransaction.quantity,
                SalesTransaction.sold_at,
                SalesTransaction.unit_price,
            ).where(SalesTransaction.product_id.in_(product_ids), SalesTransaction.sold_at >= since)
        )
        buckets: dict[uuid.UUID, list[tuple[datetime, int]]] = {pid: [] for pid in product_ids}
        for product_id, quantity, sold_at, _unit_price in result.all():
            buckets.setdefault(product_id, []).append((sold_at, int(quantity or 0)))

        stats: dict[uuid.UUID, dict[str, float]] = {}
        for product_id, rows in buckets.items():
            total = sum(qty for _, qty in rows)
            active_days = len({sold_at.date() for sold_at, _ in rows})
            avg_daily = total / days if days else 0.0
            weekday_totals: dict[int, list[int]] = {}
            for sold_at, qty in rows:
                weekday_totals.setdefault(sold_at.weekday(), []).append(qty)
            by_day: dict[Any, int] = {}
            for sold_at, qty in rows:
                key = sold_at.date() if isinstance(sold_at, datetime) else sold_at
                by_day[key] = by_day.get(key, 0) + qty
            if by_day:
                values = list(by_day.values())
                mean_day = sum(values) / len(values)
                variance = sum((value - mean_day) ** 2 for value in values) / len(values)
                std_daily = math.sqrt(variance)
            else:
                std_daily = 0.0
            stats[product_id] = {
                "units": total,
                "active_days": active_days,
                "avg_daily": avg_daily,
                "std_daily": std_daily,
                "weekday_concentration": max((sum(v) for v in weekday_totals.values()), default=0) / total
                if total
                else 0.0,
            }
        return stats

    async def analyse(
        self,
        *,
        product_ids: Sequence[uuid.UUID] | None = None,
        warehouse_id: uuid.UUID | None = None,
        top_n: int = 20,
        propose_reorders: bool = True,
    ) -> dict[str, Any]:
        if product_ids:
            products = await self.catalog.get_products(list(product_ids))
        else:
            items, _ = await self.inventory.list_paginated(warehouse_id=warehouse_id, limit=top_n)
            products = [item.product for item in items]
        if not products:
            return {"items": [], "summary": "No inventory records match the requested scope.", "proposals": []}

        ids = list({product.id for product in products})
        stats = await self._demand_stats(ids)
        items, _ = await self.inventory.list_paginated(warehouse_id=warehouse_id, limit=200)
        by_product: dict[uuid.UUID, list[Inventory]] = {}
        for item in items:
            by_product.setdefault(item.product_id, []).append(item)

        classified: list[dict[str, Any]] = []
        proposals: list[dict[str, Any]] = []
        lead_time = self.settings.default_lead_time_days
        z = Decimal(str(self.settings.service_level_z))

        aggregate_units = sum(stats.get(pid, {}).get("units", 0) for pid in ids) or 1

        for product in products:
            product_items = by_product.get(product.id, [])
            if not product_items:
                continue
            demand = stats.get(product.id, {})
            avg_daily = float(demand.get("avg_daily", 0.0))
            std_daily = float(demand.get("std_daily", 0.0))
            lead_demand = avg_daily * lead_time
            safety = float(z) * std_daily * math.sqrt(lead_time)
            recommended_reorder = int(math.ceil(lead_demand + safety))
            for item in product_items:
                projected = float(item.quantity) - avg_daily * lead_time
                status = "healthy"
                if item.quantity <= 0:
                    status = "stockout"
                elif item.quantity <= item.safety_stock:
                    status = "critical"
                elif item.quantity <= max(item.reorder_point, recommended_reorder):
                    status = "reorder"
                days_of_cover = (item.quantity / avg_daily) if avg_daily > 0 else None
                revenue_share = (demand.get("units", 0) / aggregate_units) * 100
                classification = self._classify(revenue_share, float(demand.get("weekday_concentration", 0)))
                classified.append(
                    {
                        "inventory_id": str(item.id),
                        "product_id": str(product.id),
                        "sku": product.sku,
                        "name": product.name,
                        "warehouse_id": str(item.warehouse_id),
                        "warehouse_name": item.warehouse.name,
                        "quantity": item.quantity,
                        "reorder_point": item.reorder_point,
                        "safety_stock": item.safety_stock,
                        "recommended_reorder_point": recommended_reorder,
                        "avg_daily_demand": round(avg_daily, 2),
                        "days_of_cover": round(days_of_cover, 1) if days_of_cover is not None else None,
                        "projected_after_lead_time": round(projected, 1),
                        "status": status,
                        "abc_xyz": classification,
                        "turnover_proxy": round(demand.get("units", 0) / max(item.quantity, 1), 2),
                    }
                )
                if propose_reorders and status in {"stockout", "critical", "reorder"}:
                    target = int(math.ceil(recommended_reorder + safety))
                    quantity = max(target - item.quantity, int(math.ceil(avg_daily * 7)) or 1)
                    proposals.append(
                        {
                            "inventory_id": str(item.id),
                            "product_id": str(product.id),
                            "warehouse_id": str(item.warehouse_id),
                            "sku": product.sku,
                            "name": product.name,
                            "warehouse_name": item.warehouse.name,
                            "quantity_on_hand": item.quantity,
                            "recommended_reorder_point": recommended_reorder,
                            "suggested_quantity": quantity,
                            "urgency": "high" if status in {"stockout", "critical"} else "medium",
                            "estimated_cost": float(Decimal(product.cost_price) * quantity),
                        }
                    )

        classified.sort(key=lambda item: (item["status"] == "healthy", item["days_of_cover"] or 999))
        proposals.sort(key=lambda item: item["urgency"] != "high")
        statuses = {status: sum(1 for item in classified if item["status"] == status) for status in ("stockout", "critical", "reorder", "healthy")}
        summary = (
            f"{statuses['stockout']} stockout(s), {statuses['critical']} critical and "
            f"{statuses['reorder']} below reorder point across {len(classified)} inventory position(s)."
        )
        return {
            "items": classified,
            "proposals": proposals,
            "status_counts": statuses,
            "summary": summary,
            "policy": {
                "lead_time_days": lead_time,
                "service_level_z": float(z),
                "holding_cost_rate": self.settings.holding_cost_rate,
                "stockout_cost_rate": self.settings.stockout_cost_rate,
            },
        }

    @staticmethod
    def _classify(revenue_share: float, weekday_concentration: float) -> str:
        abc = "A" if revenue_share >= 10 else "B" if revenue_share >= 3 else "C"
        xyz = "X" if weekday_concentration < 0.22 else "Y" if weekday_concentration < 0.3 else "Z"
        return f"{abc}{xyz}"

    async def apply_reorder(
        self,
        *,
        inventory_id: uuid.UUID,
        quantity: int,
        reason: str,
    ) -> dict[str, Any]:
        item = await self.session.get(Inventory, inventory_id)
        if item is None:
            raise ValueError("Inventory record not found")
        if quantity <= 0:
            raise ValueError("Reorder quantity must be positive")
        item.quantity += int(quantity)
        item.updated_at = datetime.now(UTC)
        await self.session.flush()
        return {
            "inventory_id": str(item.id),
            "product_id": str(item.product_id),
            "warehouse_id": str(item.warehouse_id),
            "added_quantity": quantity,
            "quantity_on_hand": item.quantity,
            "reason": reason,
        }

    async def list_warehouses(self) -> list[Warehouse]:
        return await self.catalog.list_warehouses()
