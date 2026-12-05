"""Deterministic rule-based pricing engine.

The engine never changes a price directly. It produces a *proposal* that becomes a
persisted approval request; only an approved proposal is applied by the approval
service. New prices are always clamped to the configured guardrails.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.models.business import Inventory, PricingHistory, Product, SalesTransaction
from app.repositories.business import CatalogRepository

logger = get_logger(__name__)

TWOPLACES = Decimal("0.01")


def _q(value: Decimal) -> Decimal:
    return value.quantize(TWOPLACES, rounding=ROUND_HALF_UP)


class PricingService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.catalog = CatalogRepository(session)

    async def _units_sold(self, product_ids: Sequence[uuid.UUID], days: int) -> dict[uuid.UUID, int]:
        if not product_ids:
            return {}
        since = datetime.now(UTC) - timedelta(days=days)
        result = await self.session.execute(
            select(SalesTransaction.product_id, SalesTransaction.quantity).where(
                SalesTransaction.product_id.in_(product_ids), SalesTransaction.sold_at >= since
            )
        )
        totals: dict[uuid.UUID, int] = {pid: 0 for pid in product_ids}
        for product_id, quantity in result.all():
            totals[product_id] = totals.get(product_id, 0) + int(quantity or 0)
        return totals

    async def _stock(self, product_ids: Sequence[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not product_ids:
            return {}
        result = await self.session.execute(
            select(Inventory.product_id, Inventory.quantity).where(Inventory.product_id.in_(product_ids))
        )
        totals: dict[uuid.UUID, int] = {pid: 0 for pid in product_ids}
        for product_id, quantity in result.all():
            totals[product_id] = totals.get(product_id, 0) + int(quantity or 0)
        return totals

    async def _last_approved(self, product_id: uuid.UUID) -> PricingHistory | None:
        result = await self.session.execute(
            select(PricingHistory)
            .where(PricingHistory.product_id == product_id, PricingHistory.approved_by_id.is_not(None))
            .order_by(PricingHistory.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    def _guardrails(self, product: Product, proposed: Decimal) -> Decimal:
        current = Decimal(product.unit_price)
        max_delta = current * Decimal(str(self.settings.max_price_change_pct))
        lower = max(Decimal("0.01"), _q(current - max_delta))
        upper = _q(current + max_delta)
        return min(max(_q(proposed), lower), upper)

    def _margin(self, price: Decimal, cost: Decimal) -> Decimal:
        if price <= 0:
            return Decimal("0")
        return _q((price - cost) / price * 100)

    async def recommend(
        self,
        *,
        product_ids: Sequence[uuid.UUID] | None = None,
        top_n: int = 20,
        apply: bool = False,
        actor_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        if not product_ids:
            top = await self.catalog.list_products(limit=top_n)
            products = top[0]
        else:
            products = await self.catalog.get_products(list(product_ids))
        if not products:
            return {"recommendations": [], "summary": "No active products were found for pricing review."}

        ids = [product.id for product in products]
        units_30 = await self._units_sold(ids, 30)
        units_90 = await self._units_sold(ids, 90)
        stock = await self._stock(ids)

        recommendations: list[dict[str, Any]] = []
        for product in products:
            current = Decimal(product.unit_price)
            cost = Decimal(product.cost_price)
            current_margin = self._margin(current, cost)
            sold_30 = units_30.get(product.id, 0)
            avg_daily = sold_30 / 30 if sold_30 else 0.0
            days_of_cover = (stock.get(product.id, 0) / avg_daily) if avg_daily > 0 else None
            proposed = current
            reasons: list[str] = []

            if current_margin < Decimal(str(self.settings.min_margin_pct * 100)):
                candidate = _q(cost / Decimal(str(1 - self.settings.target_margin_pct)))
                if candidate > proposed:
                    proposed = candidate
                    reasons.append(
                        f"Margin {current_margin}% is below the {self.settings.min_margin_pct * 100:.0f}% floor; "
                        f"repricing toward the {self.settings.target_margin_pct * 100:.0f}% target margin"
                    )
            if days_of_cover is not None and days_of_cover < 10 and current_margin < Decimal("45"):
                proposed = _q(proposed * Decimal("1.05"))
                reasons.append(f"Only {days_of_cover:.1f} days of cover against 30-day demand")
            if days_of_cover is not None and days_of_cover > 90:
                proposed = _q(proposed * Decimal("0.95"))
                reasons.append(f"Excess cover of {days_of_cover:.0f} days; a modest reduction protects cash")
            if sold_30 == 0 and (units_90.get(product.id, 0) == 0):
                proposed = _q(proposed * Decimal("0.92"))
                reasons.append("No sales in the last 90 days")

            proposed = self._guardrails(product, proposed)
            if proposed == current:
                continue
            new_margin = self._margin(proposed, cost)
            if new_margin < Decimal(str(self.settings.min_margin_pct * 100)):
                # Never propose a change that breaks the margin floor.
                proposed = self._guardrails(
                    product,
                    _q(cost / Decimal(str(1 - self.settings.min_margin_pct))),
                )
                new_margin = self._margin(proposed, cost)
                if proposed == current:
                    continue
            change_pct = _q((proposed - current) / current * 100) if current else Decimal("0")
            recommendations.append(
                {
                    "product_id": str(product.id),
                    "sku": product.sku,
                    "name": product.name,
                    "current_price": float(current),
                    "proposed_price": float(proposed),
                    "currency": product.currency,
                    "change_pct": float(change_pct),
                    "current_margin_pct": float(current_margin),
                    "proposed_margin_pct": float(new_margin),
                    "units_sold_30d": sold_30,
                    "units_sold_90d": units_90.get(product.id, 0),
                    "stock_units": stock.get(product.id, 0),
                    "days_of_cover": round(days_of_cover, 1) if days_of_cover is not None else None,
                    "reasons": reasons or ["Rule-based guardrail adjustment"],
                }
            )

        recommendations.sort(key=lambda item: abs(item["change_pct"]), reverse=True)
        summary = (
            f"{len(recommendations)} pricing change(s) proposed across {len(products)} reviewed products. "
            "Every change is limited to the configured guardrail and requires manager approval."
        )
        result: dict[str, Any] = {
            "recommendations": recommendations,
            "reviewed": len(products),
            "guardrails": {
                "max_change_pct": float(self.settings.max_price_change_pct * 100),
                "min_margin_pct": float(self.settings.min_margin_pct * 100),
                "target_margin_pct": float(self.settings.target_margin_pct * 100),
            },
            "summary": summary,
        }
        if apply:
            last_approved: dict[str, Any] = {}
            for item in recommendations:
                product_id = uuid.UUID(item["product_id"])
                history = await self._last_approved(product_id)
                last_approved[item["sku"]] = str(history.created_at) if history else None
            result["last_approved_at"] = last_approved
        return result

    async def apply_price(
        self,
        *,
        product_id: uuid.UUID,
        new_price: Decimal,
        reason: str,
        approved_by_id: uuid.UUID,
        changed_by_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        product = await self.catalog.get_product(product_id)
        if product is None:
            raise ValueError("Product not found")
        old_price = Decimal(product.unit_price)
        clamped = self._guardrails(product, Decimal(new_price))
        if clamped != Decimal(new_price):
            logger.info(
                "pricing_guardrail_applied",
                product_id=str(product_id),
                requested=str(new_price),
                applied=str(clamped),
            )
        product.unit_price = clamped
        self.session.add(
            PricingHistory(
                product_id=product.id,
                old_price=old_price,
                new_price=clamped,
                reason=reason,
                changed_by_id=changed_by_id,
                approved_by_id=approved_by_id,
                created_at=datetime.now(UTC),
            )
        )
        await self.session.flush()
        return {
            "product_id": str(product.id),
            "sku": product.sku,
            "old_price": float(old_price),
            "new_price": float(clamped),
            "approved_by_id": str(approved_by_id),
        }
