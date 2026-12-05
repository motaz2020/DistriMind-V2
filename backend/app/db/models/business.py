"""Business domain: catalogue, inventory, retailers, orders, sales and delivery."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import DeliveryStatus, OrderStatus
from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, enum_type

if TYPE_CHECKING:
    from app.db.models.identity import User


class ProductCategory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "product_categories"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_categories.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cost_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    unit: Mapped[str] = mapped_column(String(20), default="unit", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    category: Mapped[ProductCategory] = relationship(back_populates="products", lazy="joined")
    inventory_items: Mapped[list["Inventory"]] = relationship(back_populates="product")
    order_items: Mapped[list["OrderItem"]] = relationship(back_populates="product")
    sales_transactions: Mapped[list["SalesTransaction"]] = relationship(back_populates="product")
    pricing_history: Mapped[list["PricingHistory"]] = relationship(back_populates="product")


class Warehouse(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "warehouses"

    name: Mapped[str] = mapped_column(String(150), nullable=False)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    inventory_items: Mapped[list["Inventory"]] = relationship(back_populates="warehouse")
    sales_transactions: Mapped[list["SalesTransaction"]] = relationship(back_populates="warehouse")


class Inventory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("product_id", "warehouse_id", name="uq_inventory_product_warehouse"),
        Index("ix_inventory_low_stock", "warehouse_id", "quantity"),
    )

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    warehouse_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_point: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    safety_stock: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="inventory_items", lazy="joined")
    warehouse: Mapped[Warehouse] = relationship(back_populates="inventory_items", lazy="joined")


class Retailer(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "retailers"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), unique=True, nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    contact_email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6), nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User | None"] = relationship(back_populates="retailer_profile", foreign_keys=[user_id])
    assignments: Mapped[list["RetailerAssignment"]] = relationship(
        back_populates="retailer", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="retailer")
    sales_transactions: Mapped[list["SalesTransaction"]] = relationship(back_populates="retailer")


class SalesRepresentative(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "sales_representatives"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    employee_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    region: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(40))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship(back_populates="sales_rep_profile", foreign_keys=[user_id])
    assignments: Mapped[list["RetailerAssignment"]] = relationship(
        back_populates="sales_rep", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="sales_rep")


class RetailerAssignment(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "retailer_assignments"
    __table_args__ = (
        UniqueConstraint("retailer_id", "sales_rep_id", name="uq_retailer_assignment_pair"),
        Index("ix_retailer_assignments_active", "retailer_id", "is_active"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("retailers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sales_rep_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_representatives.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    retailer: Mapped[Retailer] = relationship(back_populates="assignments", lazy="joined")
    sales_rep: Mapped[SalesRepresentative] = relationship(back_populates="assignments", lazy="joined")


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_retailer_date", "retailer_id", "order_date"),)

    order_number: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("retailers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sales_rep_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sales_representatives.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "order_status"), default=OrderStatus.CONFIRMED, nullable=False, index=True
    )
    order_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)

    retailer: Mapped[Retailer] = relationship(back_populates="orders", lazy="joined")
    sales_rep: Mapped[SalesRepresentative | None] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", passive_deletes=True
    )
    sales_transactions: Mapped[list["SalesTransaction"]] = relationship(back_populates="order")
    delivery: Mapped["Delivery | None"] = relationship(back_populates="order", uselist=False)


class OrderItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (UniqueConstraint("order_id", "product_id", name="uq_order_item_product"),)

    order_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship(back_populates="order_items", lazy="joined")


class SalesTransaction(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "sales_transactions"
    __table_args__ = (
        Index("ix_sales_product_date", "product_id", "sold_at"),
        Index("ix_sales_retailer_date", "retailer_id", "sold_at"),
    )

    retailer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("retailers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), index=True
    )
    warehouse_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("warehouses.id", ondelete="SET NULL"), index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    retailer: Mapped[Retailer] = relationship(back_populates="sales_transactions")
    product: Mapped[Product] = relationship(back_populates="sales_transactions", lazy="joined")
    order: Mapped[Order | None] = relationship(back_populates="sales_transactions")
    warehouse: Mapped[Warehouse | None] = relationship(back_populates="sales_transactions")


class Vehicle(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "vehicles"

    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    capacity_units: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_per_km: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    deliveries: Mapped[list["Delivery"]] = relationship(back_populates="vehicle")


class Delivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "deliveries"
    __table_args__ = (Index("ix_deliveries_status_date", "status", "planned_date"),)

    order_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), unique=True, nullable=True, index=True
    )
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    driver_name: Mapped[str] = mapped_column(String(150), nullable=False)
    status: Mapped[DeliveryStatus] = mapped_column(
        enum_type(DeliveryStatus, "delivery_status"), default=DeliveryStatus.PLANNED, nullable=False, index=True
    )
    planned_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    route_data: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    total_distance_km: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))

    order: Mapped[Order | None] = relationship(back_populates="delivery")
    vehicle: Mapped[Vehicle] = relationship(back_populates="deliveries", lazy="joined")


class PricingHistory(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "pricing_history"
    __table_args__ = (Index("ix_pricing_history_product_date", "product_id", "created_at"),)

    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    old_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    new_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    changed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    product: Mapped[Product] = relationship(back_populates="pricing_history", lazy="joined")
    changed_by: Mapped["User | None"] = relationship(foreign_keys=[changed_by_id])
    approved_by: Mapped["User | None"] = relationship(foreign_keys=[approved_by_id])
