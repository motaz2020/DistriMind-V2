"""Idempotent demo/synthetic data seeder.

Usage::

    python -m scripts.seed            # fill missing demo data
    python -m scripts.seed --reset    # drop and recreate every table first

The seeder is safe to re-run: it keys records by unique business codes and
e-mail addresses. It never runs implicitly, so production deployments can opt
out by simply not invoking it.
"""

from __future__ import annotations

import argparse
import asyncio
import random
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.roles import ensure_roles
from app.core.config import get_settings
from app.core.enums import DeliveryStatus, OrderStatus
from app.core.security import hash_password
from app.db.base import Base
from app.db.models.business import (
    Delivery,
    Inventory,
    Order,
    OrderItem,
    PricingHistory,
    Product,
    ProductCategory,
    Retailer,
    RetailerAssignment,
    SalesRepresentative,
    SalesTransaction,
    Vehicle,
    Warehouse,
)
from app.db.models.identity import Role, User
from app.db.session import SessionLocal, engine

CATEGORIES = [
    ("Beverages", "Soft drinks, juices, water and energy drinks"),
    ("Snacks", "Chips, biscuits, nuts and confectionery"),
    ("Dairy", "Milk, cheese, yoghurt and chilled products"),
    ("Home Care", "Cleaning and laundry supplies"),
    ("Personal Care", "Hygiene and beauty products"),
    ("Pantry", "Rice, pasta, cooking oil and canned goods"),
]

PRODUCTS = [
    ("Beverages", "Sparkling Water 500ml", "12.00", "8.10"),
    ("Beverages", "Orange Juice 1L", "18.50", "12.75"),
    ("Beverages", "Cola Can 330ml", "6.00", "3.90"),
    ("Beverages", "Energy Drink 250ml", "14.00", "9.20"),
    ("Snacks", "Sea Salt Chips 150g", "9.50", "6.10"),
    ("Snacks", "Chocolate Bar 90g", "7.00", "4.40"),
    ("Snacks", "Roasted Almonds 200g", "24.00", "16.20"),
    ("Snacks", "Butter Biscuits 300g", "11.00", "7.25"),
    ("Dairy", "Full Fat Milk 1L", "8.00", "5.60"),
    ("Dairy", "Greek Yoghurt 500g", "13.50", "9.00"),
    ("Dairy", "Cheddar Cheese 250g", "21.00", "14.80"),
    ("Dairy", "Salted Butter 200g", "16.00", "10.90"),
    ("Home Care", "Dish Soap 750ml", "15.00", "9.70"),
    ("Home Care", "Laundry Detergent 2kg", "32.00", "22.00"),
    ("Home Care", "Surface Cleaner 500ml", "13.00", "8.40"),
    ("Personal Care", "Shampoo 400ml", "19.00", "12.60"),
    ("Personal Care", "Toothpaste 100ml", "9.00", "5.50"),
    ("Personal Care", "Hand Soap 250ml", "7.50", "4.60"),
    ("Pantry", "Basmati Rice 5kg", "52.00", "38.00"),
    ("Pantry", "Pasta 500g", "7.00", "4.20"),
    ("Pantry", "Olive Oil 750ml", "38.00", "27.50"),
    ("Pantry", "Canned Chickpeas 400g", "5.50", "3.30"),
    ("Pantry", "Tomato Paste 400g", "6.50", "4.00"),
    ("Pantry", "Instant Coffee 200g", "29.00", "19.80"),
]

REGIONS = [
    ("Riyadh", Decimal("24.713600"), Decimal("46.675300")),
    ("Jeddah", Decimal("21.485800"), Decimal("39.192500")),
    ("Dammam", Decimal("26.420700"), Decimal("50.088800")),
    ("Mecca", Decimal("21.389100"), Decimal("39.857900")),
    ("Medina", Decimal("24.524700"), Decimal("39.569200")),
    ("Abha", Decimal("18.216400"), Decimal("42.505300")),
]

RETAILER_NAMES = [
    "Al Noor Market",
    "City Fresh Grocery",
    "Family Corner Store",
    "Green Basket",
    "Sunrise Minimarket",
    "Desert Oasis Supplies",
    "Golden Gate Retail",
    "Neighbourhood Pantry",
]


async def _get_or_create(session: AsyncSession, model, *, defaults: dict | None = None, **filters):  # noqa: ANN001
    stmt = select(model)
    for key, value in filters.items():
        stmt = stmt.where(getattr(model, key) == value)
    found = (await session.execute(stmt)).scalar_one_or_none()
    if found is not None:
        return found, False
    record = model(**filters, **(defaults or {}))
    session.add(record)
    await session.flush()
    return record, True


async def reset_database() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)


async def seed(session: AsyncSession) -> dict[str, int]:
    settings = get_settings()
    rng = random.Random(settings.seed_random_seed)
    counts = {key: 0 for key in ("users", "retailers", "products", "sales", "orders")}

    roles = await ensure_roles(session)

    manager, created = await _get_or_create(
        session,
        User,
        email="manager@distrimind.com",
        defaults={
            "hashed_password": hash_password("ManagerDemo123!"),
            "full_name": "Maya Al-Harbi",
            "role_id": roles["manager"].id,
            "is_active": True,
            "is_verified": True,
        },
    )
    counts["users"] += int(created)

    rep_user, created = await _get_or_create(
        session,
        User,
        email="rep@distrimind.com",
        defaults={
            "hashed_password": hash_password("RepDemo123!"),
            "full_name": "Omar Al-Qahtani",
            "role_id": roles["sales_rep"].id,
            "is_active": True,
            "is_verified": True,
        },
    )
    counts["users"] += int(created)

    rep, _ = await _get_or_create(
        session,
        SalesRepresentative,
        user_id=rep_user.id,
        defaults={
            "employee_code": "REP-001",
            "full_name": rep_user.full_name,
            "region": "Riyadh",
            "phone": "+966500000001",
            "is_active": True,
        },
    )

    retailer_user, created = await _get_or_create(
        session,
        User,
        email="retailer@distrimind.com",
        defaults={
            "hashed_password": hash_password("RetailerDemo123!"),
            "full_name": "Sara Al-Otaibi",
            "role_id": roles["retailer"].id,
            "is_active": True,
            "is_verified": True,
        },
    )
    counts["users"] += int(created)

    categories: dict[str, ProductCategory] = {}
    for name, description in CATEGORIES:
        category, _ = await _get_or_create(
            session, ProductCategory, name=name, defaults={"description": description}
        )
        categories[name] = category

    warehouse, _ = await _get_or_create(
        session,
        Warehouse,
        code="WH-RUH",
        defaults={
            "name": "Central Distribution Centre",
            "city": "Riyadh",
            "latitude": Decimal("24.713600"),
            "longitude": Decimal("46.675300"),
            "is_active": True,
        },
    )

    vehicles = []
    for index, (name, capacity, cost) in enumerate(
        [
            ("Riyadh Van 1", 220, "0.85"),
            ("Riyadh Van 2", 180, "0.78"),
            ("Riyadh Truck", 600, "1.15"),
        ],
        start=1,
    ):
        vehicle, _ = await _get_or_create(
            session,
            Vehicle,
            code=f"VEH-{index:03d}",
            defaults={
                "name": name,
                "capacity_units": capacity,
                "cost_per_km": Decimal(cost),
                "is_active": True,
            },
        )
        vehicles.append(vehicle)

    products: list[Product] = []
    for index, (category_name, name, price, cost) in enumerate(PRODUCTS, start=1):
        product, created = await _get_or_create(
            session,
            Product,
            sku=f"SKU-{index:04d}",
            defaults={
                "name": name,
                "description": f"{name} supplied by DistriMind.",
                "category_id": categories[category_name].id,
                "unit_price": Decimal(price),
                "cost_price": Decimal(cost),
                "currency": "SAR",
                "unit": "unit",
                "is_active": True,
            },
        )
        products.append(product)
        counts["products"] += int(created)

    for product in products:
        inventory, _ = await _get_or_create(
            session,
            Inventory,
            product_id=product.id,
            warehouse_id=warehouse.id,
            defaults={
                "quantity": rng.randint(20, 180),
                "reorder_point": rng.randint(25, 45),
                "safety_stock": rng.randint(10, 20),
                "updated_at": datetime.now(UTC),
            },
        )
        _ = inventory

    retailer_names = RETAILER_NAMES[: max(3, min(settings.seed_num_retailers, len(RETAILER_NAMES)))]
    retailers: list[Retailer] = []
    for index, name in enumerate(retailer_names, start=1):
        if index == 1:
            profile = {
                "user_id": retailer_user.id,
                "name": name,
                "contact_email": retailer_user.email,
                "phone": "+966500000100",
            }
        else:
            profile = {"user_id": None, "name": name, "contact_email": None, "phone": None}
        region_name, latitude, longitude = REGIONS[(index - 1) % len(REGIONS)]
        retailer, created = await _get_or_create(
            session,
            Retailer,
            code=f"RET-{index:04d}",
            defaults={
                **profile,
                "address": f"{region_name} retail district",
                "city": region_name,
                "latitude": latitude + Decimal(str(rng.uniform(-0.05, 0.05))),
                "longitude": longitude + Decimal(str(rng.uniform(-0.05, 0.05))),
                "credit_limit": Decimal("50000.00"),
                "is_active": True,
            },
        )
        retailers.append(retailer)
        counts["retailers"] += int(created)
        await _get_or_create(
            session,
            RetailerAssignment,
            retailer_id=retailer.id,
            sales_rep_id=rep.id,
            defaults={"assigned_at": datetime.now(UTC), "is_active": True},
        )

    existing_sales = int(
        (await session.execute(select(SalesTransaction.id).limit(1))).scalar_one_or_none() is not None
    )
    if not existing_sales:
        horizon = max(120, settings.seed_sales_history_days)
        now = datetime.now(UTC)
        for day_offset in range(horizon):
            sold_at = now - timedelta(days=day_offset)
            weekday_factor = 1.25 if sold_at.weekday() >= 4 else 1.0
            seasonality = 1.0 + 0.18 * ((sold_at.month % 12) / 12.0)
            for product_index, product in enumerate(products):
                base = 2 + (product_index % 5)
                quantity = max(
                    1,
                    int(
                        base
                        * weekday_factor
                        * seasonality
                        * rng.uniform(0.6, 1.4)
                    ),
                )
                retailer = retailers[(day_offset + product_index) % len(retailers)]
                session.add(
                    SalesTransaction(
                        retailer_id=retailer.id,
                        product_id=product.id,
                        warehouse_id=warehouse.id,
                        quantity=quantity,
                        unit_price=product.unit_price,
                        total_amount=product.unit_price * quantity,
                        sold_at=sold_at,
                    )
                )
                counts["sales"] += 1
        await session.flush()

    existing_orders = int(
        (await session.execute(select(Order.id).limit(1))).scalar_one_or_none() is not None
    )
    if not existing_orders:
        for index in range(1, 13):
            retailer = retailers[(index - 1) % len(retailers)]
            order_date = date.today() - timedelta(days=index)
            status = (
                OrderStatus.DELIVERED
                if index <= 4
                else (OrderStatus.CONFIRMED if index <= 9 else OrderStatus.PROCESSING)
            )
            selected = rng.sample(products, k=3)
            items = []
            total = Decimal("0")
            for product in selected:
                quantity = rng.randint(2, 15)
                line_total = product.unit_price * quantity
                total += line_total
                items.append(
                    OrderItem(
                        product_id=product.id,
                        quantity=quantity,
                        unit_price=product.unit_price,
                        line_total=line_total,
                    )
                )
            order = Order(
                order_number=f"ORD-{2026}{index:04d}",
                retailer_id=retailer.id,
                sales_rep_id=rep.id,
                status=status,
                order_date=order_date,
                total_amount=total,
                notes="Synthetic demo order",
            )
            order.items = items
            session.add(order)
            await session.flush()
            if index <= 6:
                session.add(
                    Delivery(
                        order_id=order.id,
                        vehicle_id=vehicles[index % len(vehicles)].id,
                        driver_name=f"Driver {index}",
                        status=DeliveryStatus.DELIVERED if index <= 2 else DeliveryStatus.PLANNED,
                        planned_date=order_date + timedelta(days=1),
                    )
                )
            counts["orders"] += 1

    await session.commit()
    return counts


async def main(reset: bool = False) -> None:
    if reset:
        await reset_database()
    async with SessionLocal() as session:
        counts = await seed(session)
    print(  # noqa: T201 - CLI output
        "Seed complete: "
        + ", ".join(f"{key}={value}" for key, value in counts.items())
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed DistriMind demo data")
    parser.add_argument("--reset", action="store_true", help="Drop and recreate all tables first")
    args = parser.parse_args()
    asyncio.run(main(reset=args.reset))
