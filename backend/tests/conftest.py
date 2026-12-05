"""Test bootstrap and shared fixtures.

Environment is configured *before* any application module is imported so that the
settings cache and SQLAlchemy engine point at an isolated SQLite database.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
_TEST_DB_PATH = (_BACKEND_ROOT / "test_app.db").as_posix()

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{_TEST_DB_PATH}")
os.environ.setdefault("CHECKPOINTER_BACKEND", "memory")
os.environ.setdefault("LLM_PROVIDER", "none")
os.environ.setdefault("RAG_ENABLED", "false")
os.environ.setdefault("REDIS_ENABLED", "false")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-the-suite-only")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("AUTH_EXPOSE_RESET_TOKEN", "true")
os.environ.setdefault("DOCUMENTS_PATH", str(Path(__file__).resolve().parents[2] / "documents"))

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.auth.roles import ensure_roles  # noqa: E402
from app.core.enums import AgentName, ConversationMode, DeliveryStatus, OrderStatus, RoleName  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.models.business import (  # noqa: E402
    Delivery,
    Inventory,
    Order,
    OrderItem,
    Product,
    ProductCategory,
    Retailer,
    RetailerAssignment,
    SalesRepresentative,
    SalesTransaction,
    Vehicle,
    Warehouse,
)
from app.db.models.identity import User  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402

BACKEND_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
async def clean_database() -> AsyncIterator[None]:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    async with SessionLocal() as session:
        await ensure_roles(session)
        await session.commit()
    yield


@pytest.fixture
async def app() -> AsyncIterator:
    from app.agents.checkpointer import initialise_checkpointer, shutdown_checkpointer
    from app.agents.orchestrator.graph import reset_approval_graph
    from app.core.config import get_settings

    await initialise_checkpointer(get_settings())
    reset_approval_graph()
    from app.main import app as application

    application.dependency_overrides.clear()
    yield application
    application.dependency_overrides.clear()
    reset_approval_graph()
    await shutdown_checkpointer()


@pytest.fixture
async def client(app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client


async def _create_user(
    email: str,
    role: RoleName,
    password: str = "Password12345",
    full_name: str = "Test User",
) -> User:
    async with SessionLocal() as session:
        roles = await ensure_roles(session)
        user = User(
            email=email,
            hashed_password=hash_password(password),
            full_name=full_name,
            role_id=roles[role.value].id,
            is_active=True,
            is_verified=True,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.fixture
async def seed_world() -> dict[str, object]:
    """A coherent mini-business with manager, rep, retailer and history."""
    async with SessionLocal() as session:
        roles = await ensure_roles(session)
        manager = User(
            email="manager@example.com",
            hashed_password=hash_password("ManagerPass123"),
            full_name="Manager One",
            role_id=roles["manager"].id,
            is_active=True,
            is_verified=True,
        )
        rep_user = User(
            email="rep@example.com",
            hashed_password=hash_password("RepPass12345"),
            full_name="Rep One",
            role_id=roles["sales_rep"].id,
            is_active=True,
            is_verified=True,
        )
        retailer_user = User(
            email="retailer@example.com",
            hashed_password=hash_password("RetailerPass123"),
            full_name="Retailer One",
            role_id=roles["retailer"].id,
            is_active=True,
            is_verified=True,
        )
        other_retailer_user = User(
            email="retailer2@example.com",
            hashed_password=hash_password("RetailerPass456"),
            full_name="Retailer Two",
            role_id=roles["retailer"].id,
            is_active=True,
            is_verified=True,
        )
        session.add_all([manager, rep_user, retailer_user, other_retailer_user])
        await session.flush()

        rep = SalesRepresentative(
            user_id=rep_user.id,
            employee_code="REP-TEST1",
            full_name="Rep One",
            region="Riyadh",
            is_active=True,
        )
        session.add(rep)
        await session.flush()

        retailer = Retailer(
            user_id=retailer_user.id,
            name="Alpha Retail",
            code="RET-TEST1",
            contact_email=retailer_user.email,
            city="Riyadh",
            latitude=Decimal("24.7136"),
            longitude=Decimal("46.6753"),
            credit_limit=Decimal("50000"),
        )
        other_retailer = Retailer(
            user_id=other_retailer_user.id,
            name="Other Retail",
            code="RET-TEST2",
            contact_email=other_retailer_user.email,
            city="Jeddah",
            latitude=Decimal("21.4858"),
            longitude=Decimal("39.1925"),
            credit_limit=Decimal("20000"),
        )
        session.add_all([retailer, other_retailer])
        await session.flush()
        session.add(
            RetailerAssignment(
                retailer_id=retailer.id,
                sales_rep_id=rep.id,
                assigned_at=datetime.now(UTC),
                is_active=True,
            )
        )

        category = ProductCategory(name="Test Category", description="Auto-generated")
        warehouse = Warehouse(
            name="Central Warehouse",
            code="WH-CENTRAL",
            city="Riyadh",
            latitude=Decimal("24.7136"),
            longitude=Decimal("46.6753"),
            is_active=True,
        )
        vehicle = Vehicle(
            code="VEH-1",
            name="Test Van",
            capacity_units=500,
            cost_per_km=Decimal("0.8"),
            is_active=True,
        )
        session.add_all([category, warehouse, vehicle])
        await session.flush()

        products = []
        for index in range(3):
            product = Product(
                sku=f"SKU-{index + 1:03d}",
                name=f"Test Product {index + 1}",
                category_id=category.id,
                unit_price=Decimal("25.00"),
                cost_price=Decimal("18.00"),
                currency="USD",
                unit="unit",
                is_active=True,
            )
            session.add(product)
            products.append(product)
        await session.flush()

        for index, product in enumerate(products):
            session.add(
                Inventory(
                    product_id=product.id,
                    warehouse_id=warehouse.id,
                    quantity=5 if index == 0 else 80,
                    reorder_point=25,
                    safety_stock=10,
                    updated_at=datetime.now(UTC),
                )
            )

        end = datetime.now(UTC)
        for offset in range(180):
            sold_at = end - timedelta(days=offset)
            for index, product in enumerate(products):
                quantity = 3 + (offset % 4) + index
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

        order = Order(
            order_number="ORD-TEST-1",
            retailer_id=retailer.id,
            sales_rep_id=rep.id,
            status=OrderStatus.CONFIRMED,
            order_date=date.today(),
            total_amount=Decimal("125.00"),
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                order_id=order.id,
                product_id=products[0].id,
                quantity=5,
                unit_price=Decimal("25.00"),
                line_total=Decimal("125.00"),
            )
        )
        session.add(
            Delivery(
                order_id=order.id,
                vehicle_id=vehicle.id,
                driver_name="Test Driver",
                status=DeliveryStatus.PLANNED,
                planned_date=date.today() + timedelta(days=1),
            )
        )
        await session.commit()

        return {
            "manager": manager,
            "manager_email": manager.email,
            "manager_password": "ManagerPass123",
            "rep": rep,
            "rep_email": rep_user.email,
            "rep_password": "RepPass12345",
            "retailer": retailer,
            "retailer_email": retailer_user.email,
            "retailer_password": "RetailerPass123",
            "other_retailer": other_retailer,
            "other_retailer_email": other_retailer_user.email,
            "products": products,
            "warehouse": warehouse,
            "order_id": order.id,
            "category": category,
        }


async def login(client: AsyncClient, email: str, password: str) -> dict[str, str]:
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def db_session() -> AsyncIterator:
    async with SessionLocal() as session:
        yield session


@pytest.fixture
def agent_names() -> list[str]:
    return [agent.value for agent in AgentName]


_ = (ConversationMode, uuid)
