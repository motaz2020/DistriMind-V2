"""Routing Agent: OR-Tools delivery sequencing with approval for dispatch."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.helpers import clamp_text, routing_action
from app.agents.parameters import extract_date
from app.agents.schemas import AgentRequest, AgentResult
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.services.routing_service import RoutingService

logger = get_logger(__name__)


class RoutingAgent:
    name = AgentName.ROUTING

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, session: AsyncSession, request: AgentRequest) -> AgentResult:
        planned_date = extract_date(request.message)
        warehouse_id = _uuid(request.parameters.get("warehouse_id"))
        try:
            result = await RoutingService(session, self.settings).plan_delivery_route(
                warehouse_id=warehouse_id,
                planned_date=planned_date,
                max_stops=int(request.parameters.get("max_stops") or self.settings.routing_max_stops),
            )
        except Exception as exc:
            logger.warning("routing_agent_failed", error=str(exc))
            return AgentResult(
                agent=self.name, status="error", summary=f"Route planning failed: {exc}", error=str(exc)
            )

        actions = []
        if result.get("status") == "ready" and result.get("stops"):
            actions.append(
                routing_action(
                    planned_date=result["planned_date"],
                    vehicle_code=result["vehicle_code"],
                    total_distance_km=float(result["total_distance_km"]),
                    stop_count=len(result["stops"]),
                )
            )
        return AgentResult(
            agent=self.name,
            status="ok" if result.get("status") == "ready" else "skipped",
            summary=clamp_text(result.get("summary", "No route could be planned."), 900),
            data=result,
            proposed_actions=actions,
        )


def _uuid(raw: Any) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None
