"""Deterministic demand forecasting.

Primary model: XGBoost regression with calendar, lag and rolling features.
Fallback: weekday seasonal-naive model used when history is too short or the
optional native dependency is unavailable. The LLM is never used to compute
numbers.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, Sequence

import numpy as np
import pandas as pd
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.repositories.business import CatalogRepository, SalesRepository

logger = get_logger(__name__)

_FEATURES = ["t", "dow", "month", "doy_sin", "doy_cos", "is_weekend", "lag_7", "lag_14", "rolling_7"]
_WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class ForecastingService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.sales = SalesRepository(session)
        self.catalog = CatalogRepository(session)

    async def _resolve_products(
        self, product_ids: Sequence[uuid.UUID] | None, retailer_ids: Sequence[uuid.UUID] | None, top_n: int
    ) -> list[Any]:
        if product_ids:
            products = await self.catalog.get_products(list(product_ids))
            order = {pid: index for index, pid in enumerate(product_ids)}
            return sorted(products, key=lambda p: order.get(p.id, 999))
        end = datetime.now(UTC)
        start = end - timedelta(days=90)
        totals = await self.sales.product_totals(start=start, end=end, retailer_ids=retailer_ids, limit=top_n)
        ids = [uuid.UUID(row["product_id"]) for row in totals]
        return await self.catalog.get_products(ids)

    async def forecast(
        self,
        *,
        product_ids: Sequence[uuid.UUID] | None = None,
        retailer_ids: Sequence[uuid.UUID] | None = None,
        horizon_days: int | None = None,
        top_n: int = 10,
    ) -> dict[str, Any]:
        horizon = max(1, min(horizon_days or self.settings.default_forecast_horizon_days, 180))
        end = datetime.now(UTC)
        start = end - timedelta(days=self.settings.forecast_lookback_days)
        products = await self._resolve_products(product_ids, retailer_ids, top_n)
        if not products:
            return {
                "horizon_days": horizon,
                "model": "none",
                "generated_at": datetime.now(UTC).isoformat(),
                "products": [],
                "aggregate": {"predicted_units": 0, "confidence_low": 0, "confidence_high": 0},
                "insights": {"note": "No sales history is available for the requested scope"},
            }

        ids = [p.id for p in products]
        rows = await self.sales.daily_product_series(
            product_ids=ids, start=start, end=end, retailer_ids=retailer_ids
        )
        by_product: dict[uuid.UUID, list[dict[str, Any]]] = {pid: [] for pid in ids}
        for row in rows:
            pid = uuid.UUID(row["product_id"])
            if pid in by_product:
                by_product[pid].append(row)

        start_date = start.date()
        end_date = (end - timedelta(days=1)).date()
        date_index = pd.date_range(start=start_date, end=end_date, freq="D")

        forecasts: list[dict[str, Any]] = []
        total_units = 0
        total_low = 0
        total_high = 0
        methods: set[str] = set()
        weekday_totals: dict[int, float] = {}

        for product in products:
            product_rows = by_product.get(product.id, [])
            forecast = self._forecast_product(product, product_rows, date_index, horizon)
            if forecast is None:
                continue
            forecasts.append(forecast)
            total_units += int(forecast["predicted_units"])
            total_low += int(forecast["confidence_low"])
            total_high += int(forecast["confidence_high"])
            methods.add(forecast["method"])
            peak_index = _WEEKDAY_NAMES.index(forecast["peak_weekday"])
            weekday_totals[peak_index] = weekday_totals.get(peak_index, 0) + forecast["predicted_units"]

        forecasts.sort(key=lambda item: item["predicted_units"], reverse=True)
        primary_model = "xgboost" if "xgboost" in methods else "seasonal_naive"
        peak_weekday = (
            _WEEKDAY_NAMES[max(weekday_totals, key=weekday_totals.get)] if weekday_totals else "unknown"
        )
        insights = {
            "headline": f"Projected {total_units:,} units over the next {horizon} days across {len(forecasts)} products.",
            "peak_weekday": peak_weekday,
            "confidence": f"{max(0, total_low):,} – {max(0, total_high):,} units at the configured service level.",
            "method": "XGBoost with calendar, lag and rolling demand features" if primary_model == "xgboost" else "Weekday seasonal-naive fallback",
        }
        return {
            "horizon_days": horizon,
            "model": primary_model,
            "generated_at": datetime.now(UTC).isoformat(),
            "products": forecasts,
            "aggregate": {
                "predicted_units": total_units,
                "confidence_low": max(0, total_low),
                "confidence_high": max(0, total_high),
            },
            "insights": insights,
        }

    def _forecast_product(
        self,
        product: Any,
        rows: list[dict[str, Any]],
        date_index: pd.DatetimeIndex,
        horizon: int,
    ) -> dict[str, Any] | None:
        if len(date_index) < 14:
            return None
        units_by_day = {pd.Timestamp(row["day"]): float(row["quantity"]) for row in rows}
        series = pd.Series({day: units_by_day.get(day, 0.0) for day in date_index}, dtype="float64").sort_index()
        frame = pd.DataFrame({"date": series.index, "units": series.values})
        frame = _add_calendar_features(frame)
        frame["t"] = (frame["date"] - frame["date"].min()).dt.days

        history_days = int((frame["units"] > 0).sum())
        if history_days < self.settings.forecast_min_history_days:
            return self._seasonal_naive(product, frame, horizon)

        enriched = _add_lag_features(frame)
        training = enriched.dropna(subset=_FEATURES + ["units"])
        if len(training) < 30:
            return self._seasonal_naive(product, frame, horizon)

        try:
            from xgboost import XGBRegressor

            x_all = training[_FEATURES].to_numpy(dtype=float)
            y_all = training["units"].to_numpy(dtype=float)
            split = max(1, int(len(training) * 0.8))
            x_train, x_valid = x_all[:split], x_all[split:]
            y_train, y_valid = y_all[:split], y_all[split:]

            model = _new_xgb_model(self.settings.seed_random_seed)
            model.fit(x_train, y_train)
            valid_pred = np.clip(model.predict(x_valid), 0, None) if len(x_valid) else np.array([])
            residual_std = float(np.std(y_valid - valid_pred)) if len(valid_pred) else float(np.std(y_all))
            residual_std = max(residual_std, 0.5)

            model = _new_xgb_model(self.settings.seed_random_seed)
            model.fit(x_all, y_all)

            history = frame["units"].tolist()
            future_days = pd.date_range(frame["date"].max() + pd.Timedelta(days=1), periods=horizon, freq="D")
            predictions: list[float] = []
            for day in future_days:
                features = _future_features(day, frame["date"].min(), history)
                prediction = float(model.predict(np.array([features], dtype=float))[0])
                prediction = max(0.0, prediction)
                predictions.append(prediction)
                history.append(prediction)
            method = "xgboost"
            weekday_avg = frame.groupby("dow")["units"].mean()
            peak_weekday = _WEEKDAY_NAMES[int(weekday_avg.idxmax())]
            explanation = (
                f"XGBoost trained on {len(frame)} days ({history_days} with sales). "
                f"Calendar, lag and rolling features project {round(sum(predictions)):,} units over {horizon} days."
            )
        except Exception as exc:  # pragma: no cover - depends on optional xgboost runtime
            logger.warning("xgboost_unavailable_fallback", error=str(exc), product_id=str(product.id))
            return self._seasonal_naive(product, frame, horizon)

        daily = [
            {"date": day.date().isoformat(), "predicted_units": int(round(value))}
            for day, value in zip(future_days, predictions, strict=False)
        ]
        total = int(round(sum(predictions)))
        z = self.settings.service_level_z
        spread = int(round(z * residual_std * math.sqrt(horizon)))
        return self._package(product, frame, horizon, total, spread, method, peak_weekday, explanation, daily, residual_std)

    def _seasonal_naive(self, product: Any, frame: pd.DataFrame, horizon: int) -> dict[str, Any]:
        weekday_avg = frame.groupby("dow")["units"].mean()
        overall_avg = float(frame["units"].mean())
        recent = frame["units"].tail(28)
        previous = frame["units"].iloc[-56:-28] if len(frame) > 56 else frame["units"].head(28)
        recent_mean = float(recent.mean())
        previous_mean = float(previous.mean())
        trend_factor = (recent_mean + 0.1) / (previous_mean + 0.1)
        trend_factor = max(0.6, min(trend_factor, 1.8))

        future_days = pd.date_range(frame["date"].max() + pd.Timedelta(days=1), periods=horizon, freq="D")
        predictions = []
        for day in future_days:
            base = float(weekday_avg.get(day.dayofweek, overall_avg))
            predictions.append(max(0.0, base * trend_factor))
        residual_std = float((frame["units"] - frame["units"].mean()).std(ddof=0) or 0.5)
        total = int(round(sum(predictions)))
        spread = int(round(self.settings.service_level_z * residual_std * math.sqrt(horizon)))
        peak_weekday = _WEEKDAY_NAMES[int(weekday_avg.idxmax())] if not weekday_avg.empty else "unknown"
        method = "seasonal_naive"
        explanation = (
            f"Seasonal-naive fallback using {len(frame)} days of weekday averages and a "
            f"{trend_factor:.2f}x recent trend factor; projected {total:,} units over {horizon} days."
        )
        daily = [
            {"date": day.date().isoformat(), "predicted_units": int(round(value))}
            for day, value in zip(future_days, predictions, strict=False)
        ]
        return self._package(product, frame, horizon, total, spread, method, peak_weekday, explanation, daily, residual_std)

    def _package(
        self,
        product: Any,
        frame: pd.DataFrame,
        horizon: int,
        total: int,
        spread: int,
        method: str,
        peak_weekday: str,
        explanation: str,
        daily: list[dict[str, Any]],
        residual_std: float,
    ) -> dict[str, Any]:
        recent = float(frame["units"].tail(14).mean())
        previous = float(frame["units"].iloc[-28:-14].mean()) if len(frame) >= 28 else recent
        trend_pct = round(((recent - previous) / previous * 100), 2) if previous else 0.0
        return {
            "product_id": str(product.id),
            "sku": product.sku,
            "name": product.name,
            "predicted_units": max(0, total),
            "confidence_low": max(0, total - spread),
            "confidence_high": max(0, total + spread),
            "daily_average": round(total / horizon, 2),
            "trend_pct": trend_pct,
            "method": method,
            "history_days": int(len(frame)),
            "peak_weekday": peak_weekday,
            "explanation": explanation,
            "daily_forecast": daily,
            "residual_std": round(residual_std, 3),
        }


def _add_calendar_features(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["dow"] = frame["date"].dt.dayofweek
    frame["month"] = frame["date"].dt.month
    day_of_year = frame["date"].dt.dayofyear
    frame["doy_sin"] = np.sin(2 * np.pi * day_of_year / 365.25)
    frame["doy_cos"] = np.cos(2 * np.pi * day_of_year / 365.25)
    frame["is_weekend"] = (frame["dow"] >= 5).astype(float)
    return frame


def _add_lag_features(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["lag_7"] = frame["units"].shift(7)
    frame["lag_14"] = frame["units"].shift(14)
    frame["rolling_7"] = frame["units"].shift(1).rolling(7, min_periods=7).mean()
    return frame


def _future_features(day: pd.Timestamp, start: pd.Timestamp, history: list[float]) -> list[float]:
    day_of_year = day.dayofyear
    dow = day.dayofweek
    return [
        float((day - start).days),
        float(dow),
        float(day.month),
        float(np.sin(2 * np.pi * day_of_year / 365.25)),
        float(np.cos(2 * np.pi * day_of_year / 365.25)),
        float(dow >= 5),
        float(history[-7]),
        float(history[-14]),
        float(np.mean(history[-7:])),
    ]


def _new_xgb_model(seed: int):
    from xgboost import XGBRegressor

    return XGBRegressor(
        n_estimators=180,
        max_depth=3,
        learning_rate=0.08,
        subsample=0.9,
        colsample_bytree=0.9,
        objective="reg:squarederror",
        random_state=seed,
        n_jobs=2,
    )
