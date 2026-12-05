"""Human-in-the-loop approval workflow tests.

Covers the full path: agent proposal -> persisted approval -> manager approve ->
execution applied exactly once; rejection; duplicate-decision protection; expiry.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient

from tests.conftest import login


async def _awaiting_approval(client: AsyncClient, seed_world) -> tuple[dict[str, str], dict]:
    headers = await login(client, seed_world["manager_email"], seed_world["manager_password"])
    conversation = await client.post("/api/v1/conversations", json={"title": "Approvals"}, headers=headers)
    response = await client.post(
        f"/api/v1/conversations/{conversation.json()['id']}/messages",
        json={"content": "Check inventory and reorder what is low"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] == "awaiting_approval"
    assert payload["approval_id"]
    return headers, payload


async def test_inventory_approval_applies_reorder_once(client: AsyncClient, seed_world) -> None:
    headers, payload = await _awaiting_approval(client, seed_world)
    approval_id = payload["approval_id"]

    listed = await client.get("/api/v1/approvals", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == approval_id for item in listed.json()["items"])

    approved = await client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        json={"reason": "Stock is below the reorder point"},
        headers=headers,
    )
    assert approved.status_code == 200, approved.text
    decision = approved.json()
    assert decision["status"] == "executed"
    assert decision["execution_result"]

    repeated = await client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        json={"reason": "try again"},
        headers=headers,
    )
    assert repeated.status_code == 409

    execution = await client.get(f"/api/v1/executions/{payload['execution_id']}", headers=headers)
    assert execution.status_code == 200
    assert execution.json()["status"] == "completed"


async def test_rejection_does_not_execute(client: AsyncClient, seed_world) -> None:
    headers, payload = await _awaiting_approval(client, seed_world)
    rejected = await client.post(
        f"/api/v1/approvals/{payload['approval_id']}/reject",
        json={"reason": "Budget is frozen"},
        headers=headers,
    )
    assert rejected.status_code == 200
    body = rejected.json()
    assert body["status"] == "rejected"
    assert body["execution_result"] is None

    execution = await client.get(f"/api/v1/executions/{payload['execution_id']}", headers=headers)
    assert execution.json()["status"] == "rejected"


async def test_sales_rep_cannot_decide_approvals(client: AsyncClient, seed_world) -> None:
    manager_headers, payload = await _awaiting_approval(client, seed_world)
    rep_headers = await login(client, seed_world["rep_email"], seed_world["rep_password"])
    response = await client.post(
        f"/api/v1/approvals/{payload['approval_id']}/approve",
        json={"reason": "I approve"},
        headers=rep_headers,
    )
    assert response.status_code == 403


async def test_approval_expiry_blocks_execution(client: AsyncClient, seed_world) -> None:
    from app.db.session import SessionLocal
    from app.db.models.agent import ApprovalRequest

    headers, payload = await _awaiting_approval(client, seed_world)
    async with SessionLocal() as session:
        approval = await session.get(ApprovalRequest, __import__("uuid").UUID(payload["approval_id"]))
        approval.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()

    response = await client.post(
        f"/api/v1/approvals/{payload['approval_id']}/approve",
        json={"reason": "late"},
        headers=headers,
    )
    assert response.status_code == 409
    assert "expired" in response.json()["error"]["message"].lower()


async def test_approval_stats(client: AsyncClient, seed_world) -> None:
    headers, _ = await _awaiting_approval(client, seed_world)
    stats = await client.get("/api/v1/approvals/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["pending"] >= 1
