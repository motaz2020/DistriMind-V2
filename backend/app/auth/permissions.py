"""Agent permission matrix.

Permissions are enforced server-side for both automatic and direct modes.
Frontends only mirror this matrix for navigation; they are never trusted.
"""

from __future__ import annotations

from app.core.enums import AgentName, RoleName
from app.core.exceptions import PermissionDeniedError

AGENT_PERMISSIONS: dict[RoleName, set[AgentName]] = {
    RoleName.MANAGER: {
        AgentName.FORECASTING,
        AgentName.INVENTORY,
        AgentName.ROUTING,
        AgentName.PRICING,
        AgentName.RETAILER,
    },
    RoleName.SALES_REP: {
        AgentName.FORECASTING,
        AgentName.INVENTORY,
        AgentName.ROUTING,
        AgentName.RETAILER,
    },
    RoleName.RETAILER: {AgentName.RETAILER},
}


def allowed_agents(role_name: str) -> set[AgentName]:
    try:
        return set(AGENT_PERMISSIONS[RoleName(role_name)])
    except ValueError:
        return set()


def ensure_agent_allowed(role_name: str, agent: str) -> AgentName:
    try:
        agent_enum = AgentName(agent)
    except ValueError as exc:
        raise PermissionDeniedError(f"Unknown agent: {agent}") from exc
    if agent_enum not in allowed_agents(role_name):
        raise PermissionDeniedError(f"Your role cannot access the {agent_enum.value} agent")
    return agent_enum
