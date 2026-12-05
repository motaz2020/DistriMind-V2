"""Agent implementations and the deterministic agent registry."""

from __future__ import annotations

from app.agents.forecasting.agent import ForecastingAgent
from app.agents.inventory.agent import InventoryAgent
from app.agents.pricing.agent import PricingAgent
from app.agents.retailer.agent import RetailerAgent
from app.agents.routing.agent import RoutingAgent
from app.core.config import Settings
from app.core.enums import AgentName


def build_agents(settings: Settings | None = None) -> dict[AgentName, object]:
    return {
        AgentName.FORECASTING: ForecastingAgent(settings),
        AgentName.INVENTORY: InventoryAgent(settings),
        AgentName.ROUTING: RoutingAgent(settings),
        AgentName.PRICING: PricingAgent(settings),
        AgentName.RETAILER: RetailerAgent(settings),
    }


__all__ = [
    "ForecastingAgent",
    "InventoryAgent",
    "PricingAgent",
    "RetailerAgent",
    "RoutingAgent",
    "build_agents",
]
