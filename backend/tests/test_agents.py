"""Agent unit tests with mocked LLM calls (no network is used)."""

from __future__ import annotations

import pytest
from app.agents.llm.intent import IntentRouter
from app.core.enums import AgentName, RoleName


class _Structured:
    def __init__(self, agents: list[str]) -> None:
        self._agents = agents

    async def ainvoke(self, _prompt: str):
        class Result:
            agents = self._agents
            reasoning = "mocked LLM routing"

        return Result()


class _FakeLLM:
    def __init__(self, agents: list[str]) -> None:
        self._agents = agents

    def with_structured_output(self, _schema):
        return _Structured(self._agents)


class _LLMEnabledSettings:
    llm_configured = True


def _llm_router() -> IntentRouter:
    return IntentRouter(settings=_LLMEnabledSettings())  # type: ignore[arg-type]


async def test_deterministic_forecasting_intent(monkeypatch) -> None:
    monkeypatch.setattr("app.agents.llm.intent.get_chat_model", lambda **_kwargs: None)
    router = IntentRouter()
    agents, _ = await router.route(
        "Forecast demand for next month",
        RoleName.MANAGER.value,
        {AgentName.FORECASTING, AgentName.INVENTORY, AgentName.RETAILER},
    )
    assert agents[0] is AgentName.FORECASTING


async def test_combined_forecast_and_inventory_order(monkeypatch) -> None:
    monkeypatch.setattr("app.agents.llm.intent.get_chat_model", lambda **_kwargs: None)
    router = IntentRouter()
    agents, _ = await router.route(
        "Forecast demand and tell me what inventory to reorder",
        RoleName.MANAGER.value,
        {AgentName.FORECASTING, AgentName.INVENTORY, AgentName.RETAILER},
    )
    assert agents[:2] == [AgentName.FORECASTING, AgentName.INVENTORY]


async def test_retailer_always_routes_to_retailer_agent(monkeypatch) -> None:
    monkeypatch.setattr("app.agents.llm.intent.get_chat_model", lambda **_kwargs: None)
    router = IntentRouter()
    agents, _ = await router.route(
        "Show my orders and reorder stock",
        RoleName.RETAILER.value,
        {AgentName.RETAILER},
    )
    assert agents == [AgentName.RETAILER]


async def test_llm_router_filters_disallowed_agents(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.agents.llm.intent.get_chat_model",
        lambda **_kwargs: _FakeLLM(["pricing", "forecasting", "routing"]),
    )
    router = _llm_router()
    agents, reasoning = await router.route(
        "What should we price?",
        RoleName.SALES_REP.value,
        {AgentName.FORECASTING, AgentName.ROUTING, AgentName.RETAILER},
    )
    assert AgentName.PRICING not in agents
    assert agents == [AgentName.FORECASTING, AgentName.ROUTING]
    assert reasoning == "mocked LLM routing"


async def test_llm_failure_falls_back_to_keywords(monkeypatch) -> None:
    class _Exploding:
        def with_structured_output(self, _schema):
            raise RuntimeError("provider down")

    monkeypatch.setattr("app.agents.llm.intent.get_chat_model", lambda **_kwargs: _Exploding())
    router = _llm_router()
    agents, _ = await router.route(
        "Plan a delivery route for tomorrow",
        RoleName.MANAGER.value,
        {AgentName.ROUTING, AgentName.RETAILER},
    )
    assert AgentName.ROUTING in agents


async def test_pricing_guardrails_never_break_margin(db_session, seed_world) -> None:
    from app.services.pricing_service import PricingService

    service = PricingService(db_session)
    product = seed_world["products"][1]
    result = await service.recommend(product_ids=[product.id])
    for recommendation in result["recommendations"]:
        assert recommendation["proposed_price"] > 0
        assert recommendation["proposed_margin_pct"] >= 12.0 - 0.01


async def test_inventory_agent_flags_low_stock(db_session, seed_world) -> None:
    from app.agents.schemas import AgentRequest
    from app.agents.inventory.agent import InventoryAgent

    agent = InventoryAgent()
    result = await agent.run(
        db_session,
        AgentRequest(
            message="Check inventory",
            user_id=seed_world["manager"].id,
            role="manager",
        ),
    )
    assert result.status == "ok"
    assert result.proposed_actions
    assert any(action.action_type == "inventory.reorder" for action in result.proposed_actions)


async def test_forecasting_agent_returns_numeric_output(db_session, seed_world) -> None:
    from app.agents.schemas import AgentRequest
    from app.agents.forecasting.agent import ForecastingAgent

    agent = ForecastingAgent()
    result = await agent.run(
        db_session,
        AgentRequest(
            message="Forecast the next 30 days",
            user_id=seed_world["manager"].id,
            role="manager",
        ),
    )
    assert result.status == "ok"
    assert result.data["aggregate"]["predicted_units"] > 0
    assert result.data["model"] in {"xgboost", "seasonal_naive"}


async def test_retailer_agent_is_grounded(db_session, seed_world) -> None:
    from app.agents.schemas import AgentRequest
    from app.agents.retailer.agent import RetailerAgent

    agent = RetailerAgent()
    result = await agent.run(
        db_session,
        AgentRequest(
            message="What is the return policy?",
            user_id=seed_world["retailer"].user_id,
            role="retailer",
            retailer_ids=[seed_world["retailer"].id],
        ),
    )
    assert result.summary
