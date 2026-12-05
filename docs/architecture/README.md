# Architecture

This document describes DistriMind's runtime architecture, agent boundaries and human-in-the-loop (HITL) workflow. It is intentionally service-oriented inside a single deployable backend rather than a microservice split.

## System context

```mermaid
flowchart TB
    Manager([Manager])
    Rep([Sales representative])
    Retailer([Retailer])

    subgraph Frontends
        ST[Streamlit]
        NX[Next.js / React]
    end

    subgraph DistriMind["DistriMind backend (FastAPI)"]
        API[REST + SSE /api/v1]
        SEC[JWT auth + RBAC + scope filters]
        CHAT[Chat / conversation service]
        ORCH[Orchestrator]
        EXE[Approval executor]
        BUS[Business and analytics services]
        JOBS[Job API]
    end

    subgraph Agents
        F[Forecasting]
        I[Inventory]
        R[Routing]
        P[Pricing]
        RA[Retailer agent]
    end

    PG[(PostgreSQL)]
    QD[(Qdrant)]
    RD[(Redis)]
    CW[Celery worker]
    CB[Celery beat]
    PM[Prometheus]
    GR[Grafana]
    LF[Langfuse Cloud]

    Manager --> ST
    Manager --> NX
    Rep --> ST
    Rep --> NX
    Retailer --> ST
    Retailer --> NX

    ST --> API
    NX --> API
    API --> SEC
    API --> CHAT
    API --> BUS
    API --> JOBS
    CHAT --> ORCH
    ORCH --> F
    ORCH --> I
    ORCH --> R
    ORCH --> P
    ORCH --> RA
    F --> PG
    I --> PG
    R --> PG
    P --> PG
    RA --> PG
    RA --> QD
    ORCH --> EXE
    EXE --> PG
    CHAT --> PG
    JOBS --> RD
    CW --> RD
    CW --> PG
    CW --> QD
    CB --> RD
    PM --> API
    GR --> PM
    ORCH -. traces .-> LF
```

## Container/deployment view

| Container | Responsibility | Exposed |
|---|---|---|
| `backend` | FastAPI API, auth, chat, agents, approvals, metrics | 8000 |
| `worker` | Celery worker for long-running/idempotent jobs | internal |
| `beat` | Celery schedule (expiry, index refresh, daily route planning) | internal |
| `streamlit` | Analyst UI, calls backend over HTTP | 8501 |
| `web` | Next.js UI, calls backend over HTTP | 3000 |
| `postgres` | Primary relational store + LangGraph checkpoints | 5432 |
| `qdrant` | Vector store for retailer knowledge base | 6333 |
| `redis` | Celery broker/result backend and lightweight cache surface | 6379 |
| `prometheus` | Metrics scrape and alert evaluation | 9090 |
| `grafana` | Provisioned dashboards and datasource | 3001 |

Langfuse is external (cloud) and never deployed locally.

## Agent interaction

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant API as FastAPI /chat
    participant O as Orchestrator
    participant IR as Intent router
    participant A as Selected agent(s)
    participant DB as PostgreSQL
    participant Q as Qdrant

    U->>API: POST /conversations/{id}/messages
    API->>DB: create execution + persist user message
    API->>O: run(conversation, history, scope)
    O->>IR: classify message (deterministic + optional LLM)
    IR-->>O: selected agents + reasoning
    loop each selected agent
        O->>A: execute AgentRequest
        A->>DB: scoped SQL reads / deterministic computation
        A->>Q: semantic retrieval (Retailer agent only)
        A-->>O: AgentResult (+ optional ProposedAction)
        O->>DB: persist execution event
    end
    O->>DB: persist assistant message / execution status
    alt no state-changing proposal
        API-->>U: completed response
    else proposal requires approval
        O->>DB: create pending approval + interrupt graph
        API-->>U: awaiting_approval + approval_id
    end
```

## LangGraph HITL workflow

The planning pipeline is deterministic. A separate LangGraph state machine owns the approval lifecycle so the interrupt/resume semantics are graph-native.

```mermaid
stateDiagram-v2
    [*] --> pending: agent proposes action
    pending --> wait_for_decision: LangGraph interrupt()
    wait_for_decision --> rejected: manager rejects
    wait_for_decision --> executing: manager approves / Command.resume
    executing --> executed: executor revalidates + applies once
    executing --> failed: validation or execution error
    pending --> expired: timeout / expire job
    rejected --> [*]
    executed --> [*]
    failed --> [*]
    expired --> [*]
```

Key properties:

- **Persistent thread:** `approval:<approval_id>` stored by the LangGraph checkpointer (Postgres in production, memory in tests).
- **No side effect before resume:** state-changing tools run only in `apply_action`.
- **Idempotent decision:** already-decided approvals return the stored record; re-execution is blocked.
- **Scoped authority:** only managers can decide approvals; the decider is stored on the record.
- **Audit trail:** request, decision and execution outcome are recorded in `audit_logs` and `execution_events`.

## Component boundaries

- **API layer (`app/api`, routers):** request validation, auth dependencies, pagination, HTTP mapping.
- **Services (`app/services`, `app/chat`, `app/approvals`):** use cases and business rules.
- **Repositories (`app/repositories`):** SQLAlchemy queries and ownership scoping.
- **Agents (`app/agents/*`):** typed `AgentRequest -> AgentResult` contracts; deterministic business logic; optional LLM narration.
- **Orchestrator (`app/agents/orchestrator`):** selection, sequencing, execution persistence, approval graph.
- **Core (`app/core`):** config, security, logging, metrics, error envelope, middleware.
- **Workers (`app/workers`):** Celery tasks that call the same services/repositories as the API.

## Data flow rules

- Frontends never talk to PostgreSQL/Qdrant/Redis directly.
- Agents never bypass repositories/services for scoped reads.
- The Retailer Agent's SQL path is parameterised and scoped by `retailer_ids`; no arbitrary SQL.
- Pricing, inventory and routing calculations are deterministic; the LLM is used only for intent routing and optional response narration.
- Write operations proposed by agents are normalised into `ProposedAction` payloads and executed by `ApprovalExecutor` after approval.
