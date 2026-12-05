"""Deterministic executor for approved actions.

Approval payloads are untrusted JSON persisted in PostgreSQL. Every accepted
action is re-validated against current business state before it is applied.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.exceptions import BadRequestError
from app.core.logging import get_logger
from app.db.models.business import Delivery
from app.services.inventory_service import InventoryService
from app.services.pricing_service import PricingService
from app.services.routing_service import RoutingService

logger = get_logger(__name__)

SUPPORTED_ACTIONS = {"inventory.reorder", "pricing.update", "routing.dispatch"}


class ApprovalExecutor:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()

    async def execute(
        self,
        *,
        action_type: str,
        payload: dict[str, Any],
        decision_reason: str,
        approved_by_id: uuid.UUID,
        requested_by_id: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        if action_type == "inventory.reorder":
            return await self._inventory(payload, decision_reason)
        if action_type == "pricing.update":
            return await self._pricing(payload, decision_reason, approved_by_id, requested_by_id)
        if action_type == "routing.dispatch":
            return await self._routing(payload, decision_reason)
        raise BadRequestError(f"Unsupported approval action type: {action_type}")

    async def _inventory(self, payload: dict[str, Any], reason: str) -> dict[str, Any]:
        inventory_id = _uuid(payload.get("inventory_id"))
        quantity = int(payload.get("quantity") or 0)
        if inventory_id is None or quantity <= 0:
            raise BadRequestError("Invalid inventory replenishment payload")
        return await InventoryService(self.session, self.settings).apply_reorder(
            inventory_id=inventory_id,
            quantity=quantity,
            reason=reason,
        )

    async def _pricing(
        self,
        payload: dict[str, Any],
        reason: str,
        approved_by_id: uuid.UUID,
        requested_by_id: uuid.UUID | None,
    ) -> dict[str, Any]:
        product_id = _uuid(payload.get("product_id"))
        proposed = _decimal(payload.get("proposed_price"))
        if product_id is None or proposed is None:
            raise BadRequestError("Invalid pricing payload")
        return await PricingService(self.session, self.settings).apply_price(
            product_id=product_id,
            new_price=proposed,
            reason=reason or str(payload.get("reason") or "Approved pricing recommendation"),
            approved_by_id=approved_by_id,
            changed_by_id=requested_by_id,
        )

    async def _routing(self, payload: dict[str, Any], reason: str) -> dict[str, Any]:
        planned_date = payload.get("planned_date")
        if not planned_date:
            raise BadRequestError("Invalid routing payload")
        from datetime import date

        try:
            planned = date.fromisoformat(str(planned_date))
        except ValueError as exc:
            raise BadRequestError("Invalid routing date") from exc
        result = await RoutingService(self.session, self.settings).plan_delivery_route(planned_date=planned)
        if result.get("status") != "ready":
            raise BadRequestError(result.get("summary") or "Route could not be planned")
        dispatches = []
        for stop in result.get("stops", []):
            delivery_id = _uuid(stop.get("delivery_id"))
            if delivery_id is None:
                continue
            delivery = await self.session.get(Delivery, delivery_id)
            if delivery is None:
                continue
            delivery.status = "dispatched"
            delivery.route_data = {**(delivery.route_data or {}), "approved_reason": reason}
            await self.session.flush()
            dispatches.append({"delivery_id": str(delivery.id), "order_number": stop.get("order_number")})
        return {
            "planned_date": planned.isoformat(),
            "vehicle_code": result.get("vehicle_code"),
            "total_distance_km": result.get("total_distance_km"),
            "dispatched": dispatches,
            "applied_at": datetime.now(UTC).isoformat(),
        }


def _uuid(raw: Any) -> uuid.UUID | None:
    if not raw:
        return None
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


def _decimal(raw: Any):
    from decimal import Decimal, InvalidOperation

    if raw is None:
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, ValueError):
        return None
