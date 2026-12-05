# Architectural decisions

This file records the main implementation decisions made where the blueprint left room for engineering judgement.

## 1. Async SQLAlchemy + PostgreSQL, SQLite for tests

**Decision:** The application uses async SQLAlchemy sessions (`postgresql+asyncpg://` in production, `sqlite+aiosqlite://` in tests).

**Why:** FastAPI endpoints and agent runs perform I/O-bound database work; async sessions keep the API responsive and align with LangGraph/Postgres checkpointing. SQLite keeps the test suite fast and self-contained.

**Trade-off:** A few SQLite-specific test bootstrap steps are required (`StaticPool`, create-all). Production schema authority remains Alembic + PostgreSQL.

## 2. Planning pipeline is deterministic; approval lifecycle is LangGraph

**Decision:** Message handling is a plain deterministic pipeline (intent routing + selected agents). Only the approval lifecycle uses a LangGraph `StateGraph` with `interrupt()` and `Command(resume=...)`.

**Why:** Forecasting, inventory, routing and pricing must be reproducible and auditable. A graph is most valuable where it provides real value: persistent HITL pause/resume. This avoids making every numeric calculation depend on graph internals.

**Trade-off:** The orchestrator has two concepts (plan run + approval graph). The boundary is explicit and documented.

## 3. Per-execution LangGraph thread IDs

**Decision:** Each chat execution uses `execution:<uuid>` as its thread/checkpoint identity. Each approval uses `approval:<uuid>`.

**Why:** Executions are independent auditable runs. Reusing one conversation thread for every run would couple unrelated approvals/checkpoints and make replay ambiguous.

**Trade-off:** Conversation context is loaded from the relational message store, not from graph message accumulation. This is deliberate: the database is the source of truth for chat history.

## 4. Postgres checkpointer in production, memory in tests

**Decision:** `CHECKPOINTER_BACKEND=postgres|memory` controls the LangGraph checkpointer. Production defaults to Postgres; tests use memory.

**Why:** Approval interrupts must survive process restarts in real deployments. Tests must be deterministic and must not require a Postgres checkpointer service.

## 5. SSE implemented as POST + DB polling

**Decision:** Chat streaming uses `POST /conversations/{id}/stream` and polls the `execution_events` table.

**Why:** The request needs a JSON body (message content and mode) and bearer auth headers; browser `EventSource` cannot send those. Polling the DB makes the stream work across API/worker process boundaries and keeps events durable.

**Trade-off:** Slight latency (controlled by `STREAM_POLL_INTERVAL_SECONDS`). For this workload the simplicity and durability are worth it.

## 6. LLM is optional and constrained

**Decision:** `LLM_PROVIDER` supports Groq, OpenAI, Ollama, vLLM and `none`. The LLM is used for intent routing and optional narration; all calculations and state changes are deterministic.

**Why:** The platform must remain runnable and testable without paid credentials. Business decisions must be explainable.

**Trade-off:** Auto-routing quality depends on provider/model when configured; deterministic keyword routing is the safe fallback.

## 7. RAG degrades to a local lexical index

**Decision:** The knowledge service uses Qdrant + FastEmbed when available; otherwise it falls back to a deterministic local lexical ranking over the same Markdown documents.

**Why:** Retailer answers must be grounded in curated documents even when Qdrant is not running locally. The system should degrade honestly, not hallucinate.

**Trade-off:** Lexical fallback is less semantically rich than embeddings; it is still deterministic and source-cited.

## 8. Approval-gated state changes

**Decision:** Inventory reorder, price update and route dispatch are proposed as `ProposedAction` records and executed only by `ApprovalExecutor` after manager approval.

**Why:** This is the core safety property: no agent can mutate business-critical state through chat.

**Trade-off:** More workflow steps for operators; the approval queue and audit log make the trade explicit.

## 9. Sales-rep permissions include routing but not pricing

**Decision:** Sales reps can run forecasting, inventory, routing and retailer agents. Pricing is manager-only.

**Why:** Reps need planning and replenishment context for assigned retailers. Pricing changes carry margin/commercial risk and are treated as manager decisions.

## 10. Public signup creates retailers only

**Decision:** `/auth/signup` creates a retailer user/profile. Managers/sales reps are created by managers or invitation flows.

**Why:** Prevents privilege escalation through self-registration and matches the role model.

## 11. Root seeder wrappers

**Decision:** `scripts/seed_database.py` and `scripts/generate_synthetic_data.py` delegate to `backend/scripts/seed.py`.

**Why:** Keeps one idempotent implementation while satisfying the requested root-level entry points.

## 12. Docker Compose as the default runtime

**Decision:** The full stack runs through `docker-compose.yml`; `docker-compose.dev.yml` adds bind mounts and hot reload.

**Why:** The blueprint requires local reproducibility and multiple services. Compose gives clear service boundaries without Kubernetes complexity.
