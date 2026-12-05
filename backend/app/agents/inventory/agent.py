"""Inventory Agent: rule-based stock health and replenishment proposals."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.helpers import clamp_text, reorder_action
from app.agents.schemas import AgentRequest, AgentResult
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.services.inventory_service import InventoryService

logger = get_logger(__name__)


class InventoryAgent:
    name = AgentName.INVENTORY

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, session: AsyncSession, request: AgentRequest) -> AgentResult:
        product_ids = _uuid_list(request.parameters.get("product_ids"))
        warehouse_id = _uuid(request.parameters.get("warehouse_id"))
        try:
            analysis = await InventoryService(session, self.settings).analyse(
                product_ids=product_ids,
                warehouse_id=warehouse_id,
                top_n=int(request.parameters.get("top_n") or 25),
                propose_reorders=True,
            )
        except Exception as exc:
            logger.warning("inventory_agent_failed", error=str(exc))
            return AgentResult(
                agent=self.name, status="error", summary=f"Inventory analysis failed: {exc}", error=str(exc)
            )

        actions = [
            reorder_action(
                inventory_id=proposal["inventory_id"],
                product_id=proposal["product_id"],
                warehouse_id=proposal["warehouse_id"],
                sku=proposal["sku"],
                name=proposal["name"],
                quantity=proposal["suggested_quantity"],
                urgency=proposal["urgency"],
                warehouse_name=proposal["warehouse_name"],
            )
            for proposal in analysis["proposals"][:10]
        ]
        return AgentResult(
            agent=self.name,
            summary=clamp_text(analysis["summary"], 900),
            data={
                "items": analysis["items"],
                "status_counts": analysis["status_counts"],
                "policy": analysis["policy"],
                "proposals": analysis["proposals"],
            },
            proposed_actions=actions,
        )


def _uuid(raw: Any) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


def _uuid_list(raw: Any) -> list[uuid.UUID] | None:
    if not raw:
        return None
    values = []
    for item in raw:
        parsed = _uuid(item)
        if parsed:
            values.append(parsed)
    return values or None
