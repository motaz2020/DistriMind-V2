"""Intent routing across the five specialised agents.

The LLM is used when configured and available, but deterministic keyword routing
is always available as a fallback. This keeps the platform functional without an
external provider and makes intent tests deterministic.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from app.agents.parameters import extract_horizon_days
from app.core.config import Settings, get_settings
from app.core.enums import AgentName, RoleName
from app.core.llm import get_chat_model
from app.core.logging import get_logger

logger = get_logger(__name__)

_KEYWORDS: dict[AgentName, tuple[str, ...]] = {
    AgentName.FORECASTING: (
        "forecast",
        "demand",
        "predict",
        "seasonal",
        "trend",
        "توقع",
        "تنبؤ",
        "الطلب",
        "الموسم",
    ),
    AgentName.INVENTORY: (
        "inventory",
        "stock",
        "reorder",
        "replenish",
        "turnover",
        "safety stock",
        "مخزون",
        "المخزون",
        "نقص",
        "إعادة طلب",
        "اعادة طلب",
        "تعبئة",
    ),
    AgentName.ROUTING: (
        "route",
        "routing",
        "delivery",
        "dispatch",
        "vehicle",
        "driver",
        "مسار",
        "توصيل",
        "شحن",
        "مركبة",
        "سائق",
    ),
    AgentName.PRICING: (
        "price",
        "pricing",
        "margin",
        "discount",
        "profit",
        "سعر",
        "تسعير",
        "هامش",
        "خصم",
        "ربح",
    ),
    AgentName.RETAILER: (
        "my order",
        "orders",
        "purchase history",
        "policy",
        "policies",
        "product information",
        "catalog",
        "faq",
        "طلبيات",
        "طلباتي",
        "سياسة",
        "المنتجات",
        "معلومات",
        "فاتورة",
    ),
}


class _IntentLLMOutput(BaseModel):
    agents: list[str] = Field(description="Ordered agent names required to answer")
    reasoning: str = ""


class IntentRouter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @staticmethod
    def _keyword_scores(message: str) -> dict[AgentName, int]:
        lowered = message.lower()
        scores: dict[AgentName, int] = {}
        for agent, keywords in _KEYWORDS.items():
            score = 0
            for keyword in keywords:
                if re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", lowered):
                    score += 2 if " " in keyword else 1
            if score:
                scores[agent] = score
        return scores

    def _deterministic(self, message: str, allowed: set[AgentName]) -> tuple[list[AgentName], str]:
        if not allowed:
            return [], "No agents are permitted for this role"
        if allowed == {AgentName.RETAILER}:
            return [AgentName.RETAILER], "Retailers are routed to the Retailer Agent"

        scores = {agent: score for agent, score in self._keyword_scores(message).items() if agent in allowed}
        if not scores:
            # General questions (policies, product info, orders) are handled by the Retailer Agent.
            default = AgentName.RETAILER if AgentName.RETAILER in allowed else sorted(allowed)[0]
            return [default], "No specialised intent detected; defaulted to the general business agent"

        ordered = [agent for agent, _ in sorted(scores.items(), key=lambda item: item[1], reverse=True)]
        ordered = ordered[:3]
        # Forecast + inventory is a first-class combined workflow.
        if AgentName.FORECASTING in ordered and AgentName.INVENTORY in ordered:
            ordered = [AgentName.FORECASTING, AgentName.INVENTORY] + [
                a for a in ordered if a not in {AgentName.FORECASTING, AgentName.INVENTORY}
            ]
        return ordered, "Matched business keywords"

    async def _llm_route(
        self, message: str, allowed: set[AgentName], history: list[dict[str, str]]
    ) -> tuple[list[AgentName], str] | None:
        if not self.settings.llm_configured:
            return None
        llm = get_chat_model(temperature=0.0)
        if llm is None:
            return None
        allowed_values = sorted(agent.value for agent in allowed)
        recent = "\n".join(f"{item.get('role')}: {item.get('content', '')[:300]}" for item in history[-6:])
        prompt = (
            "You are the intent router for a retail and distribution business platform. "
            f"Select the minimum ordered set of agents from this allow-list: {allowed_values}. "
            "Agents: forecasting (demand/seasonality), inventory (stock/reorder), "
            "routing (delivery route optimisation), pricing (price/margin), "
            "retailer (orders, product info, policies, purchase history). "
            "Return only agents from the allow-list. If a request combines demand and replenishment, "
            "return forecasting before inventory.\n\n"
            f"Conversation so far:\n{recent or '(none)'}\n\n"
            f"User request: {message}"
        )
        try:
            structured = llm.with_structured_output(_IntentLLMOutput)
            result = await structured.ainvoke(prompt)
            selected: list[AgentName] = []
            for raw in result.agents:
                try:
                    agent = AgentName(raw.strip().lower())
                except ValueError:
                    continue
                if agent in allowed and agent not in selected:
                    selected.append(agent)
            if selected:
                return selected, result.reasoning or "LLM intent routing"
        except Exception as exc:  # provider outage should not break the platform
            logger.warning("intent_llm_failed", error=str(exc))
        return None

    async def route(
        self,
        message: str,
        role: str,
        allowed: set[AgentName],
        history: list[dict[str, str]] | None = None,
    ) -> tuple[list[AgentName], str]:
        if role == RoleName.RETAILER.value:
            return [AgentName.RETAILER], "Retailers are restricted to the Retailer Agent"
        result = await self._llm_route(message, allowed, history or [])
        if result is not None:
            return result
        return self._deterministic(message, allowed)

    def suggested_horizon(self, message: str) -> int:
        return extract_horizon_days(message, self.settings.default_forecast_horizon_days)

    @staticmethod
    def describe(agents: list[AgentName]) -> list[str]:
        return [agent.value for agent in agents]


def summarise_history(messages: list[Any], limit: int = 8) -> list[dict[str, str]]:
    summary: list[dict[str, str]] = []
    for message in messages[-limit:]:
        role = getattr(message, "role", None)
        content = getattr(message, "content", "")
        if role is None:
            continue
        role_value = role.value if hasattr(role, "value") else str(role)
        summary.append({"role": role_value, "content": content})
    return summary
