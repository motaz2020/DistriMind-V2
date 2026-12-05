"""Import every model so that Base.metadata and Alembic autogenerate see them."""

from app.db.models.agent import AgentExecution, ApprovalRequest, AuditLog, ExecutionEvent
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
from app.db.models.chat import Conversation, Message
from app.db.models.config import AppSetting
from app.db.models.identity import PasswordResetToken, RefreshToken, Role, User, UserInvitation

__all__ = [
    "AgentExecution",
    "AppSetting",
    "ApprovalRequest",
    "AuditLog",
    "Conversation",
    "Delivery",
    "ExecutionEvent",
    "Inventory",
    "Message",
    "Order",
    "OrderItem",
    "PasswordResetToken",
    "PricingHistory",
    "Product",
    "ProductCategory",
    "RefreshToken",
    "Retailer",
    "RetailerAssignment",
    "Role",
    "SalesRepresentative",
    "SalesTransaction",
    "User",
    "UserInvitation",
    "Vehicle",
    "Warehouse",
]
