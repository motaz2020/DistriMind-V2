"""Shared domain enumerations (persisted as lowercase strings)."""

from __future__ import annotations

from enum import Enum


class RoleName(str, Enum):
    MANAGER = "manager"
    SALES_REP = "sales_rep"
    RETAILER = "retailer"


class AgentName(str, Enum):
    FORECASTING = "forecasting"
    INVENTORY = "inventory"
    ROUTING = "routing"
    PRICING = "pricing"
    RETAILER = "retailer"


class ConversationMode(str, Enum):
    AUTO = "auto"
    DIRECT = "direct"


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


TERMINAL_EXECUTION_STATUSES = {
    ExecutionStatus.COMPLETED,
    ExecutionStatus.REJECTED,
    ExecutionStatus.FAILED,
}


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    EXECUTING = "executing"
    EXECUTED = "executed"
    REJECTED = "rejected"
    EXPIRED = "expired"
    FAILED = "failed"


class OrderStatus(str, Enum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    PROCESSING = "processing"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class DeliveryStatus(str, Enum):
    PLANNED = "planned"
    DISPATCHED = "dispatched"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class AuditStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"


class DocumentCategory(str, Enum):
    PRODUCT = "product"
    POLICY = "policy"
    FAQ = "faq"
    BUSINESS = "business"
