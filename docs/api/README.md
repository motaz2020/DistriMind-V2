# API reference

Base URL: `http://localhost:8000/api/v1` (configurable via `API_V1_PREFIX`).

Interactive OpenAPI docs are available at `/docs` when `APP_ENV` is not `production`. Health endpoints are also exposed at the root (`/health/live`, `/health/ready`, `/metrics`).

## Conventions

### Authentication

- `POST /auth/login` returns access and refresh tokens.
- Send `Authorization: Bearer <access_token>` on protected endpoints.
- Refresh with `POST /auth/refresh` (`{"refresh_token": "..."}`).
- Logout revokes the refresh token via `POST /auth/logout`.

### Pagination

List endpoints return:

```json
{
  "items": [],
  "total": 0,
  "limit": 50,
  "offset": 0
}
```

### Errors

All handled errors use a stable envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed",
    "details": {}
  }
}
```

Common codes: `bad_request`, `unauthorized`, `forbidden`, `not_found`, `conflict`, `validation_error`, `rate_limited`, `internal_error`.

## Health / metrics

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health/live` | none | Liveness probe |
| GET | `/health/ready` | none | Readiness (DB, Redis, checkpointer) |
| GET | `/metrics` | none | Prometheus metrics |

## Auth

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/auth/signup` | public | Create a retailer account |
| POST | `/auth/login` | public | Issue token pair |
| POST | `/auth/refresh` | public | Rotate refresh token and issue new pair |
| POST | `/auth/logout` | authenticated | Revoke refresh token |
| GET | `/auth/me` | authenticated | Current user profile |
| POST | `/auth/forgot-password` | public | Start password reset (token exposed only in dev when enabled) |
| POST | `/auth/reset-password` | public | Complete password reset |
| POST | `/auth/accept-invitation` | public | Accept manager invitation and set password |

## Users and administration

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/users` | manager | List users (filter by role/active/q) |
| POST | `/users/sales-reps` | manager | Create sales representative |
| POST | `/users/retailers` | manager | Create retailer + user |
| GET | `/users/retailers` | manager | List retailer profiles |
| GET | `/users/sales-reps` | manager | List sales reps |
| POST | `/users/assignments` | manager | Assign retailer to sales rep |
| GET | `/users/assignments` | manager | List assignments |
| POST | `/users/invitations` | manager | Create invitation |
| GET | `/users/invitations` | manager | List invitations |
| GET | `/users/audit-logs` | manager | List audit events |

## Conversations and chat

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/conversations` | authenticated | Create conversation (`mode`: auto/direct) |
| GET | `/conversations` | authenticated | List own conversations |
| GET | `/conversations/{id}` | owner | Conversation detail including messages |
| PATCH | `/conversations/{id}` | owner | Rename/archive/update mode |
| DELETE | `/conversations/{id}` | owner | Delete conversation |
| GET | `/conversations/{id}/messages` | owner | Paged messages |
| POST | `/conversations/{id}/messages` | owner | Send message (synchronous JSON response) |
| POST | `/conversations/{id}/stream` | owner | Send message and stream execution events (SSE) |

### Send message body

```json
{
  "content": "Forecast demand for Al Noor next month",
  "mode": "auto",
  "agent": null
}
```

For direct mode set `"mode": "direct"` and `"agent"` to one of `forecasting|inventory|routing|pricing|retailer` (subject to role permissions).

### SSE events

The stream emits `event:` names such as `routing`, `agent_started`, `agent_completed`, `approval_required`, `completed`, `error`, and a final `done` event with the terminal status.

## Executions

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/executions/{id}` | owner/manager | Execution status and output |
| GET | `/executions/{id}/events` | owner/manager | Persisted execution events |
| GET | `/executions/{id}/stream` | owner/manager | SSE stream of execution events |

## Approvals

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/approvals` | manager (or scoped viewer) | List approvals, filter by status |
| GET | `/approvals/stats` | manager | Counts by status |
| GET | `/approvals/{id}` | manager/scoped | Approval detail |
| POST | `/approvals/{id}/approve` | manager | Approve and execute once |
| POST | `/approvals/{id}/reject` | manager | Reject (no execution) |

Decision body:

```json
{"reason": "Approved after reviewing margin impact"}
```

## Business data

All endpoints require authentication; data is scoped by role (manager all, sales rep assigned retailers, retailer own data).

| Method | Path | Description |
|---|---|---|
| GET | `/business/products` | Product catalogue |
| GET | `/business/categories` | Product categories |
| GET | `/business/warehouses` | Warehouses |
| GET | `/business/inventory` | Inventory positions (`low_stock_only` supported) |
| GET | `/business/retailers` | Retailers in scope |
| GET | `/business/retailers/{id}` | Retailer detail |
| GET | `/business/orders` | Orders in scope |
| GET | `/business/orders/{id}` | Order detail |
| GET | `/business/sales/trend` | Revenue trend |
| GET | `/business/sales/top-products` | Top products |
| GET | `/business/deliveries` | Deliveries |
| POST | `/business/deliveries/{id}/deliver` | Mark delivered |
| GET | `/business/vehicles` | Fleet |

## Analytics

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/analytics/dashboard` | authenticated | Role-scoped dashboard payload |
| GET | `/analytics/overview` | authenticated | KPI overview |
| GET | `/analytics/revenue-trend` | authenticated | Monthly trend (`months` query) |
| GET | `/analytics/top-products` | authenticated | Top products (`limit`) |
| GET | `/analytics/retailer-performance` | manager | Retailer performance |
| GET | `/analytics/inventory-health` | manager/rep | Inventory health summary |

## Jobs

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/jobs` | manager | Queue a supported task |
| GET | `/jobs/{job_id}` | manager | Poll task status |

Supported tasks: `expire_approvals`, `refresh_knowledge_index`, `plan_daily_deliveries`.

Example:

```json
{"task": "refresh_knowledge_index"}
```

## Example: login

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"manager@distrimind.com","password":"ManagerDemo123!"}'
```

## Example: chat

```bash
curl -X POST http://localhost:8000/api/v1/conversations/<id>/messages \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"content":"Which products are below reorder point?","mode":"auto"}'
```
