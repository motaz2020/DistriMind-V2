"""Authorised retailer self-service queries and RAG-grounded answers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.db.models.business import Order, OrderItem, Retailer, SalesTransaction
from app.repositories.business import CatalogRepository, RetailerRepository
from app.services.rag.service import RAGService

logger = get_logger(__name__)


class RetailerService:
    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        rag: RAGService | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.rag = rag or RAGService(self.settings)
        self.retailers = RetailerRepository(session)
        self.catalog = CatalogRepository(session)

    async def _scoped_retailer_ids(self, retailer_ids: Sequence[uuid.UUID] | None) -> list[uuid.UUID]:
        if retailer_ids:
            return list(retailer_ids)
        return []

    async def order_history(
        self, *, retailer_ids: Sequence[uuid.UUID] | None, limit: int = 10
    ) -> list[dict[str, Any]]:
        ids = await self._scoped_retailer_ids(retailer_ids)
        if not ids:
            return []
        result = await self.session.execute(
            select(Order)
            .where(Order.retailer_id.in_(ids))
            .order_by(Order.order_date.desc())
            .limit(limit)
        )
        orders = result.scalars().all()
        payload: list[dict[str, Any]] = []
        for order in orders:
            item_rows = (
                await self.session.execute(select(OrderItem).where(OrderItem.order_id == order.id))
            ).scalars().all()
            payload.append(
                {
                    "order_id": str(order.id),
                    "order_number": order.order_number,
                    "status": order.status.value if hasattr(order.status, "value") else str(order.status),
                    "order_date": order.order_date.isoformat(),
                    "total_amount": float(order.total_amount),
                    "items": [
                        {
                            "sku": item.product.sku if item.product else None,
                            "name": item.product.name if item.product else None,
                            "quantity": item.quantity,
                            "unit_price": float(item.unit_price),
                        }
                        for item in item_rows
                    ],
                }
            )
        return payload

    async def purchase_summary(
        self, *, retailer_ids: Sequence[uuid.UUID] | None, days: int = 90
    ) -> dict[str, Any]:
        ids = await self._scoped_retailer_ids(retailer_ids)
        if not ids:
            return {"orders": 0, "units": 0, "spend": 0.0, "top_products": []}
        since = datetime.now(UTC) - timedelta(days=days)
        result = await self.session.execute(
            select(SalesTransaction).where(
                SalesTransaction.retailer_id.in_(ids), SalesTransaction.sold_at >= since
            )
        )
        rows = result.scalars().all()
        total_spend = sum((Decimal(row.total_amount) for row in rows), Decimal("0"))
        units = sum(int(row.quantity) for row in rows)
        orders = len({row.order_id for row in rows if row.order_id})
        by_product: dict[uuid.UUID, dict[str, Any]] = {}
        for row in rows:
            key = row.product_id
            bucket = by_product.setdefault(
                key,
                {
                    "product_id": str(key),
                    "sku": row.product.sku if row.product else None,
                    "name": row.product.name if row.product else None,
                    "units": 0,
                    "spend": Decimal("0"),
                },
            )
            bucket["units"] += int(row.quantity)
            bucket["spend"] += Decimal(row.total_amount)
        top_products = [
            {**item, "spend": float(item["spend"])}
            for item in sorted(by_product.values(), key=lambda item: item["units"], reverse=True)[:5]
        ]
        return {
            "window_days": days,
            "orders": orders,
            "units": units,
            "spend": float(total_spend),
            "top_products": top_products,
        }

    async def catalogue(
        self, *, search: str | None = None, limit: int = 20
    ) -> list[dict[str, Any]]:
        products, _ = await self.catalog.list_products(search=search, limit=limit)
        return [
            {
                "product_id": str(product.id),
                "sku": product.sku,
                "name": product.name,
                "category": product.category.name if product.category else None,
                "unit_price": float(product.unit_price),
                "currency": product.currency,
                "unit": product.unit,
                "description": product.description,
            }
            for product in products
        ]

    async def retailer_profile(self, retailer_id: uuid.UUID) -> dict[str, Any] | None:
        retailer = await self.retailers.get(retailer_id)
        if retailer is None:
            return None
        return {
            "retailer_id": str(retailer.id),
            "name": retailer.name,
            "code": retailer.code,
            "city": retailer.city,
            "credit_limit": float(retailer.credit_limit),
            "is_active": retailer.is_active,
        }

    async def knowledge_answer(
        self, query: str, *, category: str | None = None, top_k: int = 4
    ) -> dict[str, Any]:
        results = await self.rag.search(query, top_k=top_k, category=category)
        if not results:
            return {
                "answer": (
                    "I could not find that in the curated DistriMind knowledge base. "
                    "Please rephrase the question or contact your account manager."
                ),
                "sources": [],
                "grounded": False,
            }
        answer = " ".join(item["text"].strip() for item in results[:3]).strip()
        sources = [
            {"title": item["title"], "source": item["source"], "score": item["score"]}
            for item in results
        ]
        return {
            "answer": answer,
            "sources": sources,
            "grounded": True,
            "retrieval": results[0]["retrieval"],
        }

    async def build_context(self, retailer_id: uuid.UUID, query: str) -> dict[str, Any]:
        profile = await self.retailer_profile(retailer_id)
        orders = await self.order_history(retailer_ids=[retailer_id], limit=5)
        summary = await self.purchase_summary(retailer_ids=[retailer_id], days=90)
        knowledge = await self.knowledge_answer(query)
        return {
            "profile": profile,
            "recent_orders": orders,
            "purchase_summary": summary,
            "knowledge": knowledge,
        }

    async def resolve_retailer(self, retailer_ids: Sequence[uuid.UUID] | None) -> Retailer | None:
        ids = await self._scoped_retailer_ids(retailer_ids)
        if not ids:
            return None
        return await self.retailers.get(ids[0])


def agent_name() -> AgentName:
    return AgentName.RETAILER
