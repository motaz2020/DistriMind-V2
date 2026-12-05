"""Helpers shared by the specialised agents."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.agents.schemas import ProposedAction


def money(value: Any, currency: str = "USD") -> str:
    try:
        return f"{Decimal(str(value)):,.2f} {currency}"
    except Exception:
        return f"{value} {currency}"


def pct(value: float) -> str:
    return f"{value:+.1f}%"


def clamp_text(value: str, limit: int = 500) -> str:
    value = " ".join(value.split())
    return value if len(value) <= limit else value[: limit - 1] + "…"


def reorder_action(
    *,
    inventory_id: str,
    product_id: str,
    warehouse_id: str,
    sku: str,
    name: str,
    quantity: int,
    urgency: str,
    warehouse_name: str,
) -> ProposedAction:
    return ProposedAction(
        action_type="inventory.reorder",
        summary=clamp_text(f"Reorder {quantity} units of {sku} ({name}) for {warehouse_name} [{urgency}]"),
        payload={
            "inventory_id": inventory_id,
            "product_id": product_id,
            "warehouse_id": warehouse_id,
            "sku": sku,
            "name": name,
            "quantity": quantity,
            "urgency": urgency,
            "warehouse_name": warehouse_name,
            "reason": f"{urgency.title()} stock position below the computed reorder point",
        },
    )


def pricing_action(*, product_id: str, sku: str, name: str, current: float, proposed: float, reasons: list[str]) -> ProposedAction:
    return ProposedAction(
        action_type="pricing.update",
        summary=clamp_text(
            f"Change {sku} ({name}) from {current:,.2f} to {proposed:,.2f} ({', '.join(reasons)})"
        ),
        payload={
            "product_id": product_id,
            "sku": sku,
            "name": name,
            "current_price": current,
            "proposed_price": proposed,
            "reason": "; ".join(reasons) or "Rule-based pricing review",
        },
    )


def routing_action(*, planned_date: str, vehicle_code: str, total_distance_km: float, stop_count: int) -> ProposedAction:
    return ProposedAction(
        action_type="routing.dispatch",
        summary=clamp_text(
            f"Dispatch {vehicle_code} on {planned_date} across {stop_count} stop(s), {total_distance_km:,.1f} km"
        ),
        payload={
            "planned_date": planned_date,
            "vehicle_code": vehicle_code,
            "total_distance_km": total_distance_km,
            "stop_count": stop_count,
        },
    )
