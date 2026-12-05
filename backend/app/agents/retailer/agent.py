"""Retailer Agent: authorised self-service answers grounded in SQL + RAG."""

from __future__ import annotations

import re

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.helpers import clamp_text
from app.agents.schemas import AgentRequest, AgentResult
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.services.retailer_service import RetailerService

logger = get_logger(__name__)

_ORDER_HINTS = ("order", "orders", "purchase", "invoice", "طلبيات", "طلبات", "فاترة", "فاتورة")
_PRODUCT_HINTS = ("product", "catalog", "catalogue", "price", "sku", "منتج", "منتجات", "سعر", "كتالوج")
_POLICY_HINTS = ("policy", "policies", "faq", "return", "delivery", "payment", "سياسة", "إرجاع", "توصيل", "دفع")


class RetailerAgent:
    name = AgentName.RETAILER

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, session: AsyncSession, request: AgentRequest) -> AgentResult:
        service = RetailerService(session, self.settings)
        message = request.message.strip()
        lowered = message.lower()
        retailer_ids = request.retailer_ids or []
        is_retailer = request.role == "retailer"

        wants_orders = any(token in lowered for token in _ORDER_HINTS)
        wants_products = any(token in lowered for token in _PRODUCT_HINTS)
        wants_knowledge = any(token in lowered for token in _POLICY_HINTS) or not (wants_orders or wants_products)

        orders = []
        summary_parts: list[str] = []
        data: dict[str, object] = {}

        if wants_orders:
            orders = await service.order_history(retailer_ids=retailer_ids, limit=5)
            if is_retailer:
                purchase = await service.purchase_summary(retailer_ids=retailer_ids, days=90)
                data["purchase_summary"] = purchase
                if orders:
                    summary_parts.append(
                        f"You have {len(orders)} recent order(s); total spend over 90 days is "
                        f"{purchase['spend']:,.2f} across {purchase['units']:,} units."
                    )
                else:
                    summary_parts.append("No orders are recorded for your account yet.")
            elif orders:
                summary_parts.append(f"Found {len(orders)} recent order(s) in your authorised retailer scope.")
            else:
                summary_parts.append("No recent orders were found in the authorised retailer scope.")
            data["orders"] = orders

        if wants_products:
            search = _product_search(message)
            catalogue = await service.catalogue(search=search, limit=10)
            data["catalogue"] = catalogue
            if catalogue:
                top = catalogue[0]
                summary_parts.append(
                    f"Found {len(catalogue)} catalogue item(s); e.g. {top['sku']} — {top['name']} at "
                    f"{top['unit_price']:,.2f} {top['currency']}."
                )
            else:
                summary_parts.append("No catalogue items matched that request.")

        if wants_knowledge or not summary_parts:
            knowledge = await service.knowledge_answer(message, top_k=4)
            data["knowledge"] = knowledge
            if knowledge.get("grounded"):
                summary_parts.append(clamp_text(knowledge["answer"], 800))
            else:
                summary_parts.append(knowledge["answer"])

        if not summary_parts:
            summary_parts.append(
                "I can help with orders, purchase history, product information and DistriMind policies."
            )

        return AgentResult(
            agent=self.name,
            summary=clamp_text(" ".join(summary_parts), 1200),
            data=data,
        )


def _product_search(message: str) -> str | None:
    match = re.search(r"\b(?:sku|SKU)[-:\s]*([A-Za-z0-9-]+)", message)
    if match:
        return match.group(1)
    return None
