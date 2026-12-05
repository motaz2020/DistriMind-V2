"""Pricing Agent: deterministic proposals routed through manager approval."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.helpers import clamp_text, pricing_action
from app.agents.schemas import AgentRequest, AgentResult
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.services.pricing_service import PricingService

logger = get_logger(__name__)


class PricingAgent:
    name = AgentName.PRICING

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, session: AsyncSession, request: AgentRequest) -> AgentResult:
        try:
            result = await PricingService(session, self.settings).recommend(
                top_n=int(request.parameters.get("top_n") or 20),
                actor_id=request.user_id,
            )
        except Exception as exc:
            logger.warning("pricing_agent_failed", error=str(exc))
            return AgentResult(
                agent=self.name, status="error", summary=f"Pricing analysis failed: {exc}", error=str(exc)
            )

        actions = [
            pricing_action(
                product_id=item["product_id"],
                sku=item["sku"],
                name=item["name"],
                current=item["current_price"],
                proposed=item["proposed_price"],
                reasons=item["reasons"],
            )
            for item in result["recommendations"][:10]
        ]
        if not result["recommendations"]:
            summary = "No pricing changes are warranted under the current margin and stock guardrails."
        else:
            top = result["recommendations"][0]
            summary = (
                f"{len(result['recommendations'])} pricing change(s) proposed; largest is {top['sku']} "
                f"({top['change_pct']:+.1f}%). All changes stay within the ±"
                f"{result['guardrails']['max_change_pct']:.0f}% guardrail and require manager approval."
            )
        return AgentResult(
            agent=self.name,
            summary=clamp_text(summary, 900),
            data=result,
            proposed_actions=actions,
        )
