"""Delivery and replenishment routing with OR-Tools.

The optimiser runs on an explicit distance matrix built from synthetic geography.
When OR-Tools is unavailable the service falls back to a deterministic nearest
neighbour tour so the workflow remains usable in constrained environments.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.models.business import Delivery, Inventory, Order, Retailer, Vehicle, Warehouse
from app.repositories.business import (
    CatalogRepository,
    DeliveryRepository,
    InventoryRepository,
    VehicleRepository,
)
from app.services.geo import haversine_km

logger = get_logger(__name__)


def _point(entity: Any) -> tuple[float, float]:
    return float(entity.latitude), float(entity.longitude)


class RoutingService:
    def __init__(self, session: AsyncSession, settings: Settings | None = None) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self.catalog = CatalogRepository(session)
        self.vehicles = VehicleRepository(session)
        self.deliveries = DeliveryRepository(session)
        self.inventory = InventoryRepository(session)

    async def plan_delivery_route(
        self,
        *,
        warehouse_id: uuid.UUID | None = None,
        planned_date: date | None = None,
        max_stops: int | None = None,
    ) -> dict[str, Any]:
        planned = planned_date or (date.today() + timedelta(days=1))
        limit = max(1, min(max_stops or self.settings.routing_max_stops, 50))
        warehouses = await self.catalog.list_warehouses()
        if not warehouses:
            return {"status": "no_warehouse", "summary": "No active warehouse is configured.", "stops": []}
        warehouse = next((w for w in warehouses if warehouse_id and w.id == warehouse_id), warehouses[0])

        deliveries = await self.deliveries.list_for_routing(planned)
        if not deliveries:
            deliveries = await self._create_planned_deliveries(planned, limit)
        if not deliveries:
            return {
                "status": "no_deliveries",
                "summary": f"No deliveries are planned for {planned.isoformat()}.",
                "planned_date": planned.isoformat(),
                "stops": [],
            }

        vehicles = await self.vehicles.list_active()
        if not vehicles:
            return {
                "status": "no_vehicle",
                "summary": "No active delivery vehicle is available.",
                "planned_date": planned.isoformat(),
                "stops": [],
            }

        deliveries = deliveries[:limit]
        stops: list[dict[str, Any]] = []
        for delivery in deliveries:
            order = delivery.order
            retailer = order.retailer if order is not None else None
            if retailer is None:
                continue
            stops.append(
                {
                    "delivery_id": str(delivery.id),
                    "order_id": str(order.id) if order is not None else None,
                    "order_number": order.order_number if order is not None else None,
                    "retailer_id": str(retailer.id),
                    "retailer_name": retailer.name,
                    "city": retailer.city,
                    "latitude": float(retailer.latitude),
                    "longitude": float(retailer.longitude),
                    "units": sum(item.quantity for item in (order.items if order is not None else [])),
                }
            )
        if not stops:
            return {
                "status": "no_stops",
                "summary": "Planned deliveries have no retailer stops.",
                "planned_date": planned.isoformat(),
                "stops": [],
            }

        vehicle = max(vehicles, key=lambda item: item.capacity_units)
        total_units = sum(stop["units"] for stop in stops)
        if total_units > vehicle.capacity_units:
            # Trim furthest stops to respect capacity; remaining stops stay for the next wave.
            depot_lat, depot_lon = _point(warehouse)
            stops.sort(key=lambda stop: haversine_km(depot_lat, depot_lon, stop["latitude"], stop["longitude"]))
            kept: list[dict[str, Any]] = []
            used = 0
            for stop in stops:
                if used + stop["units"] > vehicle.capacity_units:
                    break
                kept.append(stop)
                used += stop["units"]
            if not kept:
                kept = stops[:1]
            deferred = len(stops) - len(kept)
            stops = kept
        else:
            deferred = 0

        order_indices, distance_km, legs = self._optimise(warehouse, stops)
        ordered_stops = [stops[index] for index in order_indices]

        route_payload = {
            "warehouse_id": str(warehouse.id),
            "warehouse_name": warehouse.name,
            "vehicle_id": str(vehicle.id),
            "vehicle_code": vehicle.code,
            "planned_date": planned.isoformat(),
            "total_distance_km": round(distance_km, 2),
            "legs": legs,
            "stops": ordered_stops,
            "deferred_stops": deferred,
            "optimiser": "ortools" if self._ortools_available() else "nearest_neighbour",
        }
        available = await self._apply_proposals(route_payload, deliveries)
        route_payload["status"] = "ready"
        route_payload["summary"] = (
            f"{len(ordered_stops)} stop(s) sequenced for {vehicle.code} on {planned.isoformat()} "
            f"covering {round(distance_km, 1)} km."
            + (f" {deferred} stop(s) deferred for capacity." if deferred else "")
        )
        route_payload["available_history"] = available
        return route_payload

    async def _create_planned_deliveries(self, planned: date, limit: int) -> list[Delivery]:
        result = await self.session.execute(
            select(Order)
            .where(Order.order_date <= planned)
            .order_by(Order.order_date.asc())
            .limit(limit)
        )
        orders = list(result.scalars().all())
        if not orders:
            return []
        vehicles = await self.vehicles.list_active()
        if not vehicles:
            return []
        vehicle = max(vehicles, key=lambda item: item.capacity_units)
        created: list[Delivery] = []
        for index, order in enumerate(orders):
            existing = await self.session.execute(
                select(Delivery).where(Delivery.order_id == order.id)
            )
            if existing.scalar_one_or_none() is not None:
                continue
            delivery = Delivery(
                order_id=order.id,
                vehicle_id=vehicle.id,
                driver_name=f"Driver {index + 1:02d}",
                planned_date=planned,
                status="planned",
            )
            self.session.add(delivery)
            created.append(delivery)
        await self.session.flush()
        return created

    def _ortools_available(self) -> bool:
        try:
            import ortools  # noqa: F401

            return True
        except Exception:
            return False

    def _matrix(self, warehouse: Warehouse, stops: Sequence[dict[str, Any]]) -> list[list[int]]:
        depot = _point(warehouse)
        points = [depot] + [(stop["latitude"], stop["longitude"]) for stop in stops]
        matrix: list[list[int]] = []
        for lat1, lon1 in points:
            row: list[int] = []
            for lat2, lon2 in points:
                row.append(int(round(haversine_km(lat1, lon1, lat2, lon2) * 1000)))
            matrix.append(row)
        return matrix

    def _optimise(
        self, warehouse: Warehouse, stops: Sequence[dict[str, Any]]
    ) -> tuple[list[int], float, list[dict[str, Any]]]:
        matrix = self._matrix(warehouse, stops)
        indices: list[int] = list(range(len(stops)))
        chosen: list[int]
        if self._ortools_available() and len(stops) > 1:
            try:
                chosen = self._solve_tsp(matrix)
            except Exception as exc:  # pragma: no cover - optional native runtime
                logger.warning("ortools_failed_fallback", error=str(exc))
                chosen = self._nearest_neighbour(matrix, indices)
        else:
            chosen = self._nearest_neighbour(matrix, indices)

        legs: list[dict[str, Any]] = []
        total = 0.0
        previous = 0
        for index in chosen:
            stop = stops[index]
            node = index + 1
            distance = matrix[previous][node] / 1000.0
            total += distance
            legs.append(
                {
                    "from": "warehouse" if previous == 0 else stops[previous - 1]["retailer_name"],
                    "to": stop["retailer_name"],
                    "distance_km": round(distance, 2),
                }
            )
            previous = node
        back = matrix[previous][0] / 1000.0
        total += back
        if chosen:
            legs.append(
                {
                    "from": stops[previous - 1]["retailer_name"],
                    "to": "warehouse",
                    "distance_km": round(back, 2),
                }
            )
        return chosen, total, legs

    def _nearest_neighbour(self, matrix: list[list[int]], remaining: Sequence[int]) -> list[int]:
        pending = list(remaining)
        chosen: list[int] = []
        current = 0
        while pending:
            next_index = min(pending, key=lambda index: matrix[current][index + 1])
            chosen.append(next_index)
            pending.remove(next_index)
            current = next_index + 1
        return chosen

    def _solve_tsp(self, matrix: list[list[int]]) -> list[int]:
        from ortools.constraint_solver import pywrapcp, routing_enums_pb2

        size = len(matrix)
        manager = pywrapcp.RoutingIndexManager(size, 1, 0)
        routing = pywrapcp.RoutingModel(manager)

        def distance_callback(from_index: int, to_index: int) -> int:
            return matrix[manager.IndexToNode(from_index)][manager.IndexToNode(to_index)]

        callback_index = routing.RegisterTransitCallback(distance_callback)
        routing.SetArcCostEvaluatorOfAllVehicles(callback_index)
        parameters = pywrapcp.DefaultRoutingSearchParameters()
        parameters.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
        parameters.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
        parameters.time_limit.FromSeconds(2)
        solution = routing.SolveWithParameters(parameters)
        if solution is None:
            raise RuntimeError("OR-Tools could not find a route")
        route: list[int] = []
        index = routing.Start(0)
        while not routing.IsEnd(index):
            node = manager.IndexToNode(index)
            if node != 0:
                route.append(node - 1)
            index = solution.Value(routing.NextVar(index))
        return route

    async def _apply_proposals(self, route_payload: dict[str, Any], deliveries: Sequence[Delivery]) -> list[dict[str, Any]]:
        """Persist the computed route when a delivery already exists; staged otherwise."""
        stops = {stop["delivery_id"]: stop for stop in route_payload["stops"]}
        applied: list[dict[str, Any]] = []
        for delivery in deliveries:
            stop = stops.get(str(delivery.id))
            if stop is None:
                continue
            delivery.route_data = {
                "sequence": route_payload["stops"].index(stop) + 1,
                "vehicle_code": route_payload["vehicle_code"],
                "planned_date": route_payload["planned_date"],
                "total_distance_km": route_payload["total_distance_km"],
                "legs": route_payload["legs"],
            }
            delivery.total_distance_km = Decimal(str(route_payload["total_distance_km"]))
            applied.append({"delivery_id": str(delivery.id), "order_number": stop["order_number"]})
        await self.session.flush()
        return applied

    async def plan_replenishment(
        self,
        *,
        warehouse_id: uuid.UUID | None = None,
        horizon_days: int = 14,
        top_n: int = 20,
    ) -> dict[str, Any]:
        warehouses = await self.catalog.list_warehouses()
        if not warehouses:
            return {"status": "no_warehouse", "summary": "No active warehouse is configured.", "recommendations": []}
        warehouse = next((w for w in warehouses if warehouse_id and w.id == warehouse_id), warehouses[0])
        items, _ = await self.inventory.list_paginated(warehouse_id=warehouse.id, low_stock_only=True, limit=top_n)
        recommendations = []
        for item in items:
            # Order-up-to policy: reorder point plus a safety buffer, consistent
            # with the inventory service. Never double count the shortage.
            target = max(item.reorder_point + item.safety_stock, item.reorder_point)
            suggested = max(target - item.quantity, 1)
            recommendations.append(
                {
                    "product_id": str(item.product_id),
                    "sku": item.product.sku,
                    "name": item.product.name,
                    "warehouse_id": str(warehouse.id),
                    "quantity_on_hand": item.quantity,
                    "reorder_point": item.reorder_point,
                    "safety_stock": item.safety_stock,
                    "suggested_order_quantity": int(suggested),
                    "estimated_cost": float(Decimal(item.product.cost_price) * suggested),
                }
            )
        return {
            "status": "ready",
            "summary": f"{len(recommendations)} replenishment recommendation(s) for {warehouse.name} over {horizon_days} days.",
            "warehouse_id": str(warehouse.id),
            "warehouse_name": warehouse.name,
            "recommendations": recommendations,
        }

    async def list_deliveries(self, *, limit: int = 50, offset: int = 0) -> tuple[list[Delivery], int]:
        return await self.deliveries.list_paginated(limit=limit, offset=offset)

    async def available_vehicles(self) -> list[Vehicle]:
        return await self.vehicles.list_active()
