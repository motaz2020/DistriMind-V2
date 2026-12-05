# DistriMind — Multi-Agent Retail & Distribution Management Platform

DistriMind is a production-oriented, full-stack reference implementation of an AI-assisted retail and distribution operation. Five specialised agents (forecasting, inventory, routing, pricing and retailer support) answer questions through a single FastAPI backend. Any agent proposal that would change business state is routed through a persistent LangGraph human-in-the-loop approval gate before it can execute.

Both frontends — Streamlit and Next.js — are pure API clients. All business rules, permissions, persistence and agent orchestration live in the backend.

---

## Features

| Area | What is implemented |
|---|---|
| Forecasting | XGBoost with deterministic seasonal/weekly fallback, confidence intervals, demand drivers |
| Inventory | Deterministic reorder points, safety stock, ABC/XYZ classification, days of cover |
| Routing | OR-Tools capacity-constrained route planning, distance/cost estimates, per-order plan persistence |
| Pricing | Margin guardrails, elasticity-based proposals, competitor-aware scenario analysis |
| Retailer | Qdrant RAG over curated policy/FAQ/product documents with SQL access, scoped to owned retailers |
| Orchestration | Deterministic intent routing plus direct-agent mode, per-execution event log, SSE streaming |
| HITL | LangGraph `interrupt()`/`Command(resume=...)`, persistent approvals, exactly-once execution, expiry |
| Security | Argon2 passwords, JWT access/refresh tokens, RBAC, backend-enforced retailer ownership |
| Jobs | Celery worker + beat, Redis broker, idempotent tasks, explicit job status API |
| Observability | Structured JSON logs, request/correlation IDs, Prometheus metrics, Grafana dashboard, optional Langfuse Cloud |
| Data | PostgreSQL + Alembic, Qdrant vectors, idempotent synthetic seeder (English/Arabic knowledge base) |

---

## Architecture

```mermaid
flowchart LR
    subgraph Clients
        ST[Streamlit UI]
        NW[Next.js UI]
    end

    subgraph Backend["FastAPI backend"]
        API["/api/v1 REST + SSE"]
        AUTH[Auth / RBAC]
        ORCH[Orchestrator + LangGraph approval graph]
        AG[5 specialised agents]
        AP[Approval executor / audit]
    end

    subgraph Data
        PG[(PostgreSQL)]
        Q[(Qdrant)]
        R[(Redis)]
    end

    subgraph Workers
        W[Celery worker]
        B[Celery beat]
    end

    subgraph Observability
        PR[Prometheus]
        GF[Grafana]
        LF[Langfuse Cloud]
    end

    ST --> API
    NW --> API
    API --> AUTH
    API --> ORCH
    ORCH --> AG
    AG --> PG
    AG --> Q
    ORCH --> AP
    AP --> PG
    API --> R
    W --> R
    W --> PG
    B --> R
    PR --> API
    GF --> PR
    ORCH -. optional .-> LF
```

Detailed diagrams and design decisions: [`docs/architecture/README.md`](docs/architecture/README.md).

### Request lifecycle

1. A user sends a chat message over REST or SSE.
2. The backend creates an execution row and an isolated LangGraph thread (`execution:<uuid>`), loads recent conversation history and the caller's retailer scope.
3. The orchestrator selects one or more agents (auto intent routing or explicit direct-agent mode) and runs them deterministically.
4. Agent results are persisted as messages and execution events.
5. If an agent proposes a state change, the orchestrator starts a second LangGraph approval graph (`approval:<uuid>`) which interrupts. The execution becomes `awaiting_approval`.
6. A manager reviews the queue and approves or rejects. Approval resumes the graph with `Command(resume=...)`; the executor re-validates the payload and applies the change exactly once. All decisions are audited.

---

## Technology stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.x (async), Alembic, Argon2, PyJWT
- **Agents:** LangChain, LangGraph (Postgres checkpointing), XGBoost/pandas, OR-Tools, deterministic rules
- **LLM providers:** Groq (default), OpenAI, Ollama, vLLM, or `none`; switch with `LLM_PROVIDER`
- **Data:** PostgreSQL 16, Qdrant, Redis
- **Jobs:** Celery worker + beat
- **Frontends:** Streamlit 1.41, Next.js 14 (App Router) + TypeScript + Tailwind
- **Ops:** Docker Compose, Prometheus, Grafana, structured JSON logs, optional Langfuse Cloud

---

## Repository structure

```text
backend/
  app/
    api/            health, metrics, versioned router
    agents/         orchestrator, forecasting, inventory, routing, pricing, retailer, executor
    approvals/      HITL queue and decision endpoints
    auth/ users/    identity, RBAC, invitations, audit log
    business/       read APIs and analytics
    chat/           conversations, messages, SSE, executions
    core/           config, security, logging, metrics, middleware, errors
    db/ models/     SQLAlchemy models
    repositories/   data access
    services/       business logic and RAG
    workers/        Celery app, tasks, job router
    observability/  Langfuse adapter
  documents/        curated Markdown knowledge base
  migrations/       Alembic environment and revisions
  scripts/          idempotent seeder
  tests/            unit, integration and security tests
frontend/
  streamlit/        Streamlit API client and app
  web/              Next.js application
infrastructure/
  prometheus/       scrape config and alert rules
  grafana/          datasource and dashboard provisioning
docs/
  architecture/ api/ database/ development/
docker-compose.yml        full stack
docker-compose.dev.yml    hot-reload overrides
scripts/                  root-level seeder wrappers
```

---

## Prerequisites

- Docker Engine 24+ with Compose v2.24+ (for the optional `env_file` syntax)
- Python 3.12 and [uv](https://docs.astral.sh/uv/) for local backend development
- Node.js 20+ for local Next.js development
- API keys only for the features you enable (Groq/OpenAI/Langfuse/SMTP); everything else runs without credentials

> The repository does not contain a `.env` file. Only `.env.example` is committed.

---

## Quick start (Docker Compose)

```bash
cp .env.example .env
# Edit .env: set a strong SECRET_KEY and, if desired, GROQ_API_KEY / Langfuse keys.

docker compose up -d --build

# Apply migrations (backend does this on first boot) and load demo data:
docker compose --profile seed run --rm seed
```

Open:

| Service | URL | Notes |
|---|---|---|
| Next.js UI | http://localhost:3000 | Primary browser UI |
| Streamlit UI | http://localhost:8501 | Analyst UI |
| FastAPI docs | http://localhost:8000/docs | Disabled when `APP_ENV=production` |
| Health | http://localhost:8000/health/ready | Checks DB, Redis and checkpointer |
| Prometheus | http://localhost:9090 | Scrapes `/metrics` every 15s |
| Grafana | http://localhost:3001 | `admin` / `admin` by default — change in `.env` |
| Qdrant | http://localhost:6333 | Vector store UI/API |

Demo accounts created by the seeder:

| Role | Email | Password |
|---|---|---|
| Manager | `manager@distrimind.com` | `ManagerDemo123!` |
| Sales representative | `rep@distrimind.com` | `RepDemo123!` |
| Retailer | `retailer@distrimind.com` | `RetailerDemo123!` |

Hot-reload development stack:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Stop without deleting data: `docker compose down`. Delete volumes as well: `docker compose down -v`.

---

## Local development without Docker

The backend needs a reachable PostgreSQL. Redis, Qdrant and an LLM are optional and degrade gracefully.

```bash
uv venv .venv312 --python 3.12
.venv312\Scripts\activate        # Windows
# source .venv312/bin/activate   # macOS/Linux

uv pip install -r backend/requirements-dev.txt
cd backend
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload --port 8000
```

Run both frontends against `http://localhost:8000/api/v1`:

```bash
# Streamlit
uv pip install -r frontend/streamlit/requirements.txt
streamlit run frontend/streamlit/app.py

# Next.js
cd frontend/web
npm install
npm run dev
```

See [`docs/development/README.md`](docs/development/README.md) for the full environment variable reference and troubleshooting.

---

## Configuration

Copy `.env.example` to `.env` and adjust. Important groups:

- **Security:** `SECRET_KEY`, token lifetimes, `CORS_ORIGINS`, `FRONTEND_URL`
- **Database/checkpointer:** `DATABASE_URL`, `CHECKPOINTER_BACKEND` (`postgres` / `memory` for tests)
- **Redis/Celery:** `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- **RAG:** `RAG_ENABLED`, `QDRANT_URL`, `EMBEDDING_MODEL`, `DOCUMENTS_PATH`
- **LLM:** `LLM_PROVIDER`, `LLM_MODEL`, provider API keys; use `none` for fully deterministic operation
- **Observability:** `LANGFUSE_ENABLED` + keys, `LOG_JSON`
- **Business rules:** service level, holding/stockout costs, margin bounds, lead time, routing limits
- **Seeding:** `SEED_*` variables controlling the deterministic synthetic world

Production safety: `APP_ENV=production` rejects default/short `SECRET_KEY` values and wildcard CORS origins at startup.

---

## Database and migrations

Alembic is configured for async SQLAlchemy. The initial revision materialises the full ORM metadata; subsequent revisions are standard autogenerate diffs.

```bash
cd backend
alembic upgrade head
alembic revision --autogenerate -m "describe change"
alembic upgrade head
```

The synthetic seeder is idempotent (business codes and emails are unique keys):

```bash
python -m scripts.seed              # insert what is missing
python -m scripts.seed --reset      # drop and recreate everything first
```

Schema and ER diagram: [`docs/database/README.md`](docs/database/README.md).

---

## API

All endpoints are under `/api/v1` and use JSON. Errors follow:

```json
{"error": {"code": "forbidden", "message": "...", "details": {}}}
```

List endpoints return `{"items": [...], "total": n, "limit": n, "offset": n}`.

Authentication: `POST /auth/login` or `/auth/signup` returns access/refresh tokens. Send `Authorization: Bearer <access_token>`; refresh with `POST /auth/refresh`.

Key route groups:

- `/auth/*` — signup (retailer only), login, refresh, logout, me, password reset, invitations
- `/users/*` — user management, retailer assignments, audit log
- `/conversations/*` — CRUD, messages, SSE stream
- `/executions/*` — execution state, event log, SSE
- `/approvals/*` — queue, stats, approve, reject
- `/business/*` — products, categories, warehouses, inventory, retailers, orders, sales, deliveries, vehicles
- `/analytics/*` — dashboard and supporting analytics
- `/jobs` — submit/status for Celery tasks

Full reference: [`docs/api/README.md`](docs/api/README.md). Interactive OpenAPI docs are served at `/docs` outside production.

---

## Roles and permissions

| Capability | Manager | Sales representative | Retailer |
|---|---|---|---|
| Forecasting / Inventory / Routing agents | ✓ | ✓ | — |
| Pricing agent | ✓ | — | — |
| Retailer agent (knowledge + scoped SQL) | ✓ | ✓ | ✓ |
| Approve / reject actions | ✓ | — | — |
| Create users / invitations / assignments | ✓ | — | — |
| Audit log, jobs, deliveries | ✓ | — | — |
| Business data scope | all | assigned retailers only | own retailer only |

Public signup always creates a retailer account. Staff accounts are created by a manager.

---

## Observability

- **Logs:** structlog JSON with `request_id`, `correlation_id`, method, path, status and duration.
- **Metrics:** `/metrics` exposes `distrimind_*` counters, histograms and gauges for HTTP, agents, approvals, Celery and dependency health.
- **Dashboards/alerts:** provisioned into Grafana from `infrastructure/grafana`; Prometheus rules in `infrastructure/prometheus/alerts.yml`.
- **Tracing:** set `LANGFUSE_ENABLED=true` with cloud keys to instrument agent/LLM runs. With no keys, tracing stays off — it is never faked.

---

## Tests

```bash
cd backend
..\.venv312\Scripts\python.exe -m pytest tests -q --no-header -p no:warnings
```

The suite covers business calculations, intent routing, agent tools, multi-agent coordination, approval/resume, authentication, role escalation, cross-user data access and error paths. Unit tests mock external LLM calls. Tests run against SQLite plus an in-memory checkpointer; production runs PostgreSQL with `AsyncPostgresSaver`.

---

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `/health/ready` returns 503 | Check PostgreSQL connectivity and that migrations ran; inspect `docker compose logs backend`. |
| Redis warnings at startup | Redis is optional for API reads; start the redis service or set `REDIS_ENABLED=false`. |
| Retailer answers say knowledge is local | Qdrant is unreachable; RAG degraded to the deterministic lexical index. Check `QDRANT_URL`. |
| LLM calls do not happen | `LLM_PROVIDER=none` or the provider key is unset. Deterministic agents still work. |
| Approval stays pending | Only managers can decide; expired approvals need the `expire_approvals` job or beat. |
| Next.js shows API errors in browser | `NEXT_PUBLIC_API_BASE_URL` must be a browser-reachable URL (default `http://localhost:8000/api/v1`). |
| Streamlit cannot log in | `DISTRIMIND_API_URL` must include `/api/v1` and be reachable from the Streamlit container. |

---

## Documentation

- [Architecture, agent interaction and LangGraph HITL diagrams](docs/architecture/README.md)
- [Architectural decisions and trade-offs](docs/architecture/decisions.md)
- [API reference](docs/api/README.md)
- [Database schema and ER diagram](docs/database/README.md)
- [Development setup, env reference and troubleshooting](docs/development/README.md)

---

DistriMind is intentionally built without Kubernetes, placeholder integrations or duplicated business logic. External services that require credentials are configured through environment variables and degrade explicitly when not configured.
