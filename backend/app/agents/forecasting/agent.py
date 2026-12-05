"""Forecasting Agent: deterministic demand projection with optional LLM narration."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.helpers import clamp_text
from app.agents.parameters import extract_horizon_days
from app.agents.schemas import AgentRequest, AgentResult
from app.core.config import Settings, get_settings
from app.core.enums import AgentName
from app.core.logging import get_logger
from app.services.forecasting_service import ForecastingService

logger = get_logger(__name__)


class ForecastingAgent:
    name = AgentName.FORECASTING

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def run(self, session: AsyncSession, request: AgentRequest) -> AgentResult:
        horizon = extract_horizon_days(
            request.message,
            int(request.parameters.get("horizon_days") or self.settings.default_forecast_horizon_days),
        )
        product_ids = _uuid_list(request.parameters.get("product_ids"))
        try:
            service = ForecastingService(session, self.settings)
            result = await service.forecast(
                product_ids=product_ids,
                retailer_ids=request.retailer_ids,
                horizon_days=horizon,
                top_n=int(request.parameters.get("top_n") or 10),
            )
        except Exception as exc:  # surfaced to the user instead of crashing the graph
            logger.warning("forecasting_agent_failed", error=str(exc))
            return AgentResult(
                agent=self.name,
                status="error",
                summary=f"Forecasting could not complete: {exc}",
                error=str(exc),
            )

        products = result.get("products", [])
        if not products:
            return AgentResult(
                agent=self.name,
                status="skipped",
                summary=result.get("insights", {}).get("note", "No demand history is available for this scope."),
                data=result,
            )

        top = products[0]
        aggregate = result["aggregate"]
        summary = (
            f"Demand forecast ({horizon} days, {result['model']}): "
            f"{aggregate['predicted_units']:,} units projected "
            f"({aggregate['confidence_low']:,}–{aggregate['confidence_high']:,} at the configured service level). "
            f"Top product {top['sku']} ({top['name']}) is projected at {top['predicted_units']:,} units, "
            f"peak day {top['peak_weekday']}."
        )
        return AgentResult(
            agent=self.name,
            summary=clamp_text(summary, 900),
            data=result,
        )


def _uuid_list(raw: Any) -> list[uuid.UUID] | None:
    if not raw:
        return None
    values: list[uuid.UUID] = []
    for item in raw:
        try:
            values.append(uuid.UUID(str(item)))
        except (ValueError, TypeError):
            continue
    return values or None
