# Database

DistriMind uses PostgreSQL as the primary relational store. Alembic manages schema migrations; LangGraph stores approval checkpoints in PostgreSQL (separate schema by default).

## Entity relationship diagram

```mermaid
erDiagram
    roles ||--o{ user_roles : grants
    users ||--o{ user_roles : has
    users ||--o{ refresh_tokens : owns
    users ||--o| sales_representatives : profile
    users ||--o| retailers : profile
    users ||--o{ conversations : owns
    users ||--o{ agent_executions : requests
    users ||--o{ approvals : decides
    users ||--o{ audit_logs : acts

    sales_representatives ||--o{ retailer_assignments : manages
    retailers ||--o{ retailer_assignments : assigned
    retailers ||--o{ orders : places
    retailers ||--o{ sales_transactions : generates

    product_categories ||--o{ products : groups
    products ||--o{ inventory : stocked
    products ||--o{ sales_transactions : sold
    products ||--o{ order_items : ordered
    warehouses ||--o{ inventory : holds

    orders ||--o{ order_items : contains
    orders ||--o| deliveries : fulfilled_by
    vehicles ||--o{ deliveries : used

    conversations ||--o{ messages : contains
    conversations ||--o{ agent_executions : runs
    agent_executions ||--o{ execution_events : emits
    agent_executions ||--o{ approvals : may_require
    agent_executions ||--o{ messages : produces
```

## Table groups

### Identity / access control

- `users` — account identity, hashed password, active flags.
- `roles`, `user_roles` — RBAC (`manager`, `sales_rep`, `retailer`).
- `refresh_tokens` — rotated refresh tokens (hashed), revocation metadata.
- `invitations` — manager-issued invitations with expiry/acceptance.
- `password_reset_tokens` — one-time reset tokens.
- `audit_logs` — immutable security/business audit trail.

### Business domain

- `sales_representatives` — sales rep profile linked to a user.
- `retailers` — retailer profile/contact/location/credit limit, optional user link.
- `retailer_assignments` — active sales rep to retailer ownership.
- `product_categories`, `products` — catalogue.
- `warehouses`, `vehicles` — fulfilment assets.
- `inventory` — product/warehouse stock position and reorder settings.
- `sales_transactions` — historical sales facts used by forecasting/analytics.
- `orders`, `order_items` — retailer orders.
- `deliveries` — route/dispatch state for orders.
- `pricing_history` — price change record.

### Chat and orchestration

- `conversations` — per-user chat thread metadata (mode/selected agent).
- `messages` — user/assistant/system messages plus agent metadata.
- `agent_executions` — one row per orchestration run, status, payload, result.
- `execution_events` — ordered event log used by SSE and audit/debug.

### HITL approvals

- `approvals` — proposed action, payload, status, requester/decider, decision reason, execution result, expiry.

### Configuration

- `system_config` — optional runtime configuration values.

## Migrations

Alembic is configured in `backend/alembic.ini` and `backend/migrations/`.

```bash
cd backend
alembic upgrade head                               # apply
alembic revision --autogenerate -m "add field"     # generate
alembic downgrade -1                               # rollback one revision
```

Notes:

- The initial revision materialises the SQLAlchemy metadata to keep the first schema exactly aligned with the ORM.
- `DATABASE_URL` is read from settings; the Docker entrypoint runs `alembic upgrade head` when `RUN_MIGRATIONS=true`.
- LangGraph checkpoint tables are managed by LangGraph in the configured checkpointer schema (`CHECKPOINTER_SCHEMA`, default `langgraph`).

## Data integrity and indexing

Key constraints/indexes (non-exhaustive):

- Unique: user email, role name, product SKU, retailer code, order number, refresh/reset/invitation tokens.
- Foreign keys across identity, business, chat and approval tables.
- Composite uniqueness for user-role membership, retailer assignment, and inventory product/warehouse position.
- Time/status indexes for approval queueing, execution polling, and analytics queries.

## Seed data

`backend/scripts/seed.py` creates a deterministic synthetic dataset (configurable via `SEED_*`):

- roles and demo users (manager, sales rep, retailer)
- sales rep / retailer profiles and assignment
- categories, products, warehouses, vehicles
- 540 days of sales history with seasonality and weekday effects
- inventory positions, orders and deliveries

The seeder is idempotent and supports `--reset`.
