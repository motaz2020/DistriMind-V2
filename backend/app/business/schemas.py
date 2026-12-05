"""Business read-model schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import Field

from app.core.schemas import APIModel


class CategoryOut(APIModel):
    id: uuid.UUID
    name: str
    description: str | None


class ProductOut(APIModel):
    id: uuid.UUID
    sku: str
    name: str
    description: str | None
    category_id: uuid.UUID
    category: str | None = None
    unit_price: Decimal
    cost_price: Decimal
    currency: str
    unit: str
    is_active: bool

    @classmethod
    def from_model(cls, product: Any) -> "ProductOut":
        return cls(
            id=product.id,
            sku=product.sku,
            name=product.name,
            description=product.description,
            category_id=product.category_id,
            category=product.category.name if product.category else None,
            unit_price=product.unit_price,
            cost_price=product.cost_price,
            currency=product.currency,
            unit=product.unit,
            is_active=product.is_active,
        )


class WarehouseOut(APIModel):
    id: uuid.UUID
    name: str
    code: str
    city: str
    latitude: Decimal
    longitude: Decimal
    is_active: bool


class InventoryOut(APIModel):
    id: uuid.UUID
    product_id: uuid.UUID
    warehouse_id: uuid.UUID
    quantity: int
    reorder_point: int
    safety_stock: int
    updated_at: datetime
    sku: str | None = None
    product_name: str | None = None
    warehouse_name: str | None = None
    low_stock: bool = False

    @classmethod
    def from_model(cls, item: Any) -> "InventoryOut":
        return cls(
            id=item.id,
            product_id=item.product_id,
            warehouse_id=item.warehouse_id,
            quantity=item.quantity,
            reorder_point=item.reorder_point,
            safety_stock=item.safety_stock,
            updated_at=item.updated_at,
            sku=item.product.sku if item.product else None,
            product_name=item.product.name if item.product else None,
            warehouse_name=item.warehouse.name if item.warehouse else None,
            low_stock=item.quantity <= item.reorder_point,
        )


class RetailerOut(APIModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    code: str
    contact_email: str | None
    phone: str | None
    address: str | None
    city: str
    latitude: Decimal
    longitude: Decimal
    credit_limit: Decimal
    is_active: bool
    assigned_sales_rep_id: uuid.UUID | None = None

    @classmethod
    def from_model(cls, retailer: Any) -> "RetailerOut":
        active = [a for a in (retailer.assignments or []) if a.is_active]
        return cls(
            id=retailer.id,
            user_id=retailer.user_id,
            name=retailer.name,
            code=retailer.code,
            contact_email=retailer.contact_email,
            phone=retailer.phone,
            address=retailer.address,
            city=retailer.city,
            latitude=retailer.latitude,
            longitude=retailer.longitude,
            credit_limit=retailer.credit_limit,
            is_active=retailer.is_active,
            assigned_sales_rep_id=active[0].sales_rep_id if active else None,
        )


class OrderItemOut(APIModel):
    id: uuid.UUID
    product_id: uuid.UUID
    sku: str | None = None
    name: str | None = None
    quantity: int
    unit_price: Decimal
    line_total: Decimal


class OrderOut(APIModel):
    id: uuid.UUID
    order_number: str
    retailer_id: uuid.UUID
    retailer_name: str | None = None
    sales_rep_id: uuid.UUID | None
    status: str
    order_date: date
    total_amount: Decimal
    notes: str | None
    items: list[OrderItemOut] = Field(default_factory=list)

    @classmethod
    def from_model(cls, order: Any) -> "OrderOut":
        return cls(
            id=order.id,
            order_number=order.order_number,
            retailer_id=order.retailer_id,
            retailer_name=order.retailer.name if order.retailer else None,
            sales_rep_id=order.sales_rep_id,
            status=order.status.value if hasattr(order.status, "value") else str(order.status),
            order_date=order.order_date,
            total_amount=order.total_amount,
            notes=order.notes,
            items=[
                OrderItemOut(
                    id=item.id,
                    product_id=item.product_id,
                    sku=item.product.sku if item.product else None,
                    name=item.product.name if item.product else None,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    line_total=item.line_total,
                )
                for item in (order.items or [])
            ],
        )


class DeliveryOut(APIModel):
    id: uuid.UUID
    order_id: uuid.UUID | None
    vehicle_id: uuid.UUID
    driver_name: str
    status: str
    planned_date: date
    route_data: dict[str, Any] | None
    total_distance_km: Decimal | None
    vehicle_code: str | None = None

    @classmethod
    def from_model(cls, delivery: Any) -> "DeliveryOut":
        return cls(
            id=delivery.id,
            order_id=delivery.order_id,
            vehicle_id=delivery.vehicle_id,
            driver_name=delivery.driver_name,
            status=delivery.status.value if hasattr(delivery.status, "value") else str(delivery.status),
            planned_date=delivery.planned_date,
            route_data=delivery.route_data,
            total_distance_km=delivery.total_distance_km,
            vehicle_code=delivery.vehicle.code if delivery.vehicle else None,
        )


class VehicleOut(APIModel):
    id: uuid.UUID
    code: str
    name: str
    capacity_units: int
    cost_per_km: Decimal
    is_active: bool


class SalesPoint(APIModel):
    month: str
    revenue: float
    transactions: int
