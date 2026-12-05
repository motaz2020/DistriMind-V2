"""Structured forecasting output schemas (documentation + validation reference)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DailyForecastPoint(BaseModel):
    date: str
    predicted_units: int = Field(ge=0)


class ProductForecast(BaseModel):
    product_id: str
    sku: str
    name: str
    predicted_units: int = Field(ge=0)
    confidence_low: int = Field(ge=0)
    confidence_high: int = Field(ge=0)
    daily_average: float = Field(ge=0)
    trend_pct: float
    method: str
    history_days: int
    peak_weekday: str
    explanation: str
    daily_forecast: list[DailyForecastPoint]


class ForecastAggregate(BaseModel):
    predicted_units: int = Field(ge=0)
    confidence_low: int = Field(ge=0)
    confidence_high: int = Field(ge=0)


class ForecastResult(BaseModel):
    horizon_days: int = Field(ge=1)
    model: str
    generated_at: str
    products: list[ProductForecast]
    aggregate: ForecastAggregate
    insights: dict[str, str]
