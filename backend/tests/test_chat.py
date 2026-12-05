"""Chat pipeline: agent routing, approvals, RBAC scoping and SSE events."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import login


async def _create_conversation(client: AsyncClient, headers: dict[str, str], **overrides) -> dict:
    response = await client.post("/api/v1/conversations", json={"title": "Test"} | overrides, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_manager_forecast_message_completes(client: AsyncClient, seed_world) -> None:
    headers = await login(client, seed_world["manager_email"], seed_world["manager_password"])
    conversation = await _create_conversation(client, headers)
    response = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "Forecast demand for the next 30 days"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "completed"
    assert "forecast" in payload["message"]["content"].lower()
    assert "forecasting" in payload["selected_agents"]


async def test_retailer_cannot_access_pricing_agent(client: AsyncClient, seed_world) -> None:
    headers = await login(client, seed_world["retailer_email"], seed_world["retailer_password"])
    conversation = await _create_conversation(client, headers)
    response = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "Change the pricing on my products", "mode": "direct", "agent": "pricing"},
        headers=headers,
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "permission_denied"


async def test_retailer_is_scoped_to_own_orders(client: AsyncClient, seed_world) -> None:
    headers = await login(client, seed_world["retailer_email"], seed_world["retailer_password"])
    response = await client.get("/api/v1/business/orders", headers=headers)
    assert response.status_code == 200
    orders = response.json()["items"]
    assert orders
    assert all(order["retailer_id"] == str(seed_world["retailer"].id) for order in orders)

    other = await client.get(
        f"/api/v1/business/retailers/{seed_world['other_retailer'].id}", headers=headers
    )
    assert other.status_code == 403


async def test_sales_rep_sees_only_assigned_retailers(client: AsyncClient, seed_world) -> None:
    headers = await login(client, seed_world["rep_email"], seed_world["rep_password"])
    response = await client.get("/api/v1/business/retailers", headers=headers)
    assert response.status_code == 200
    retailers = response.json()["items"]
    assert [item["id"] for item in retailers] == [str(seed_world["retailer"].id)]


async def test_conversation_history_is_isolated(client: AsyncClient, seed_world) -> None:
    manager = await login(client, seed_world["manager_email"], seed_world["manager_password"])
    retailer = await login(client, seed_world["retailer_email"], seed_world["retailer_password"])
    conversation = await _create_conversation(client, manager)
    denied = await client.get(f"/api/v1/conversations/{conversation['id']}", headers=retailer)
    assert denied.status_code == 404


async def test_execution_events_are_recorded(client: AsyncClient, seed_world) -> None:
    headers = await login(client, seed_world["manager_email"], seed_world["manager_password"])
    conversation = await _create_conversation(client, headers)
    response = await client.post(
        f"/api/v1/conversations/{conversation['id']}/messages",
        json={"content": "Show inventory health"},
        headers=headers,
    )
    execution_id = response.json()["execution_id"]
    events = await client.get(f"/api/v1/executions/{execution_id}/events", headers=headers)
    assert events.status_code == 200
    types = [event["event_type"] for event in events.json()]
    assert "started" in types
    assert {"completed", "approval_required"} & set(types)
