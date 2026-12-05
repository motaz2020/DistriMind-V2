"""Security tests: RBAC matrix, ownership scoping, token handling."""

from __future__ import annotations

import pytest

from app.auth.permissions import AGENT_PERMISSIONS, ensure_agent_allowed
from app.core.enums import AgentName, RoleName
from app.core.exceptions import PermissionDeniedError


@pytest.mark.parametrize(
    ("role", "agent", "allowed"),
    [
        (RoleName.MANAGER, AgentName.PRICING, True),
        (RoleName.MANAGER, AgentName.FORECASTING, True),
        (RoleName.SALES_REP, AgentName.PRICING, False),
        (RoleName.SALES_REP, AgentName.FORECASTING, True),
        (RoleName.RETAILER, AgentName.PRICING, False),
        (RoleName.RETAILER, AgentName.RETAILER, True),
        (RoleName.RETAILER, AgentName.ROUTING, False),
    ],
)
def test_agent_permission_matrix(role: RoleName, agent: AgentName, allowed: bool) -> None:
    if allowed:
        assert ensure_agent_allowed(role.value, agent.value) is agent
    else:
        with pytest.raises(PermissionDeniedError):
            ensure_agent_allowed(role.value, agent.value)


def test_every_role_has_at_least_one_agent() -> None:
    for role in RoleName:
        assert AGENT_PERMISSIONS[role]


async def test_unauthenticated_requests_are_rejected(client) -> None:
    for path in ("/api/v1/business/products", "/api/v1/conversations", "/api/v1/approvals"):
        response = await client.get(path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "authentication_failed"


async def test_tampered_token_is_rejected(client) -> None:
    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"}
    )
    assert response.status_code == 401


async def test_manager_only_endpoints(client, seed_world) -> None:
    from tests.conftest import login

    retailer = await login(client, seed_world["retailer_email"], seed_world["retailer_password"])
    for path in ("/api/v1/users", "/api/v1/approvals", "/api/v1/users/audit-logs"):
        response = await client.get(path, headers=retailer)
        assert response.status_code == 403, path


async def test_error_envelope_shape(client) -> None:
    response = await client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    assert set(response.json()["error"]) == {"code", "message", "details"}
