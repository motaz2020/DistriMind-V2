# Project: Multi-Agent Retail & Distribution Management Platform

## 1. Your Role

Act as a Senior AI Architect, Backend Engineer, Agentic AI Engineer, DevOps Engineer, and Software Architect.

Your responsibility is to design and implement a complete, production-oriented Multi-Agent AI Business Operations Platform.

This is not a simple chatbot project. It is a complete application with:
- A multi-agent system using LangChain and LangGraph.
- A FastAPI backend.
- Authentication and role-based authorization.
- PostgreSQL and Qdrant.
- Background task processing.
- Human-in-the-Loop workflows.
- LLM and infrastructure observability.
- Two frontend applications.
- Docker-based deployment.

Build a maintainable, modular, secure, and extensible application following software engineering best practices.

Do not implement everything as one large Python file or put all business logic inside LangGraph nodes.

---

## 2. Business Overview

The application is a Retail and Distribution Management Platform powered by multiple specialized AI agents.

The system helps managers, sales representatives, and retailers interact with business data through natural-language conversations.

It supports:
- Demand forecasting.
- Inventory management.
- Delivery route optimization.
- Product pricing optimization.
- Retailer analytics and information retrieval.
- Multi-agent collaboration.
- Business recommendations.
- Approval-based business operations.

The application uses synthetic business data initially. It must not depend on external ERP or CRM systems.

## 3. User Roles and Permissions

Implement Role-Based Access Control (RBAC) with three roles.

### Manager
- Access all business analytics.
- Interact with all specialized agents.
- View forecasting results.
- Manage inventory.
- Review pricing recommendations.
- Optimize delivery routes.
- Access all retailer information.
- Approve or reject business operations.
- Manage sales representatives and retailer assignments.
- View audit logs.

### Sales Representative
- Access assigned retailers only.
- View assigned retailer information.
- Access permitted order and sales information.
- Request recommendations.
- Interact with permitted agents.
- View assigned delivery and sales information.

### Retailer
- Access their own profile.
- View their own orders.
- View purchase history.
- Browse available products.
- Ask questions about products and policies.
- Interact with the Retailer Agent.

Security requirements:
- Never trust frontend role information.
- Enforce authorization in the backend.
- Validate resource ownership.
- Prevent cross-user and cross-role data access.
- Never expose sensitive business data through agent tools.

## 4. Technology Stack

Use the following technologies.

### Backend
- Python
- FastAPI
- Pydantic
- SQLAlchemy 2.x
- Alembic
- PostgreSQL
- JWT authentication
- Argon2 password hashing

### Agentic AI
- LangChain
- LangGraph
- Groq API as the initial LLM provider
- Provider-independent model integration
- Structured outputs and tool calling
- LangGraph checkpointing

### Databases
- PostgreSQL: Primary transactional database.
- Qdrant: Vector database for RAG and semantic retrieval.
- Redis: Caching and task broker.

Do not introduce FAISS unless a specific technical requirement justifies it.

### Background Processing
- Celery
- Redis

### Observability
- Langfuse Cloud: LLM and agent observability.
- Prometheus: Metrics collection.
- Grafana: Monitoring dashboards and alerting.
- Python structured logging.
- OpenTelemetry where appropriate.

### Frontend
- Streamlit: Initial Python dashboard and chat interface.
- React / Next.js: Independent web frontend.
- Both frontends must communicate with the same FastAPI backend.

### Deployment
- Docker
- Docker Compose
- Persistent volumes
- Health checks
- Environment-based configuration

Do not introduce Kubernetes into the initial implementation.

---

## 5. Overall System Architecture

Design the application using a Modular Monolith architecture.

Maintain clear separation between:

1. API Layer
2. Authentication and Authorization
3. Application / Use Case Layer
4. Agent Orchestration Layer
5. Specialized Agent Layer
6. Business Logic Layer
7. Data Access Layer
8. Infrastructure Layer
9. Background Worker Layer
10. Observability Layer
11. Frontend Applications

The FastAPI backend should be the central entry point for both frontends.

The LangGraph orchestrator should be responsible for agent coordination, workflow execution, routing, and human approval.

Do not tightly couple FastAPI endpoints to individual agent implementations.

Define clear interfaces between the API, application services, agents, and business services.

---

## 6. Multi-Agent Architecture

Build five specialized agents.

### 6.1 Forecasting Agent

Responsibilities:
- Analyze historical sales data.
- Forecast future product demand.
- Identify seasonal trends.
- Generate demand predictions.
- Provide forecasting explanations.

Technology:
- Python
- XGBoost
- Pandas
- Scikit-learn where appropriate
- PostgreSQL

This agent should primarily use deterministic forecasting logic rather than relying on an LLM to calculate predictions.

### 6.2 Inventory Agent

Responsibilities:
- Monitor inventory levels.
- Identify low-stock products.
- Calculate reorder quantities.
- Analyze inventory turnover.
- Recommend replenishment.
- Coordinate with the Forecasting Agent.

Implement inventory calculations using Python business logic and configurable business rules.

### 6.3 Routing Agent

Responsibilities:
- Optimize delivery routes.
- Analyze delivery locations.
- Minimize total delivery distance or cost.
- Consider vehicle capacity and delivery constraints.
- Generate optimized delivery plans.

Technology:
- Python
- Google OR-Tools

Use synthetic geographic and delivery data. Do not require paid mapping APIs for the initial implementation.

### 6.4 Pricing Agent

Responsibilities:
- Analyze product prices.
- Calculate profit margins.
- Analyze pricing rules.
- Generate pricing recommendations.
- Evaluate proposed price changes.

Implement calculations using deterministic Python business logic.

### 6.5 Retailer Agent

Responsibilities:
- Answer retailer questions.
- Retrieve product information.
- Retrieve company policies and documentation.
- Analyze retailer purchase history.
- Retrieve order information.
- Perform authorized business analytics.

Implement a hybrid RAG and SQL architecture.

Use:
- Qdrant for semantic retrieval.
- PostgreSQL for structured business queries.
- LangChain for tool integration.
- Appropriate authorization checks before every retrieval operation.

Never allow arbitrary unrestricted SQL execution.

---

## 7. LangGraph Orchestration

Build a central LangGraph orchestrator.

Responsibilities:
- Understand user intent.
- Identify the appropriate agent.
- Route requests to specialized agents.
- Coordinate multiple agents.
- Maintain shared workflow state.
- Handle tool execution.
- Apply business rules.
- Handle errors and retries.
- Manage human approvals.
- Generate final responses.

Support two interaction modes.

### Automatic Mode
The orchestrator automatically identifies which agent or agents should handle the request.

Example:

"Analyze next month's demand and recommend inventory replenishment."

Workflow:
1. Orchestrator identifies the required agents.
2. Forecasting Agent predicts demand.
3. Inventory Agent calculates reorder quantities.
4. Orchestrator evaluates the results.
5. Approval is requested if a business-changing operation is proposed.
6. The workflow resumes after approval.
7. The user receives the final response.

### Direct Agent Mode
Users can explicitly select:
- Forecasting Agent.
- Inventory Agent.
- Routing Agent.
- Pricing Agent.
- Retailer Agent.

Direct agent access must still respect user permissions.

### Agent Implementation Strategy

Use a hybrid implementation:
- LangGraph subgraphs or specialized agent workflows for complex multi-step reasoning.
- Python services and deterministic tools for forecasting, inventory calculations, route optimization, and pricing calculations.

Do not force every business operation through an LLM.

Use structured input and output schemas between agents.

---

## 8. Human-in-the-Loop (HITL)

Implement approval workflows using LangGraph interrupts and persistent checkpoints.

Business-changing operations must not execute without the required approval.

Examples:
- Purchase/reorder execution.
- Product price changes.
- Delivery route execution or dispatch.
- Other operations configured as approval-required.

Workflow:
1. Agent proposes an action.
2. Business rules validate the proposal.
3. LangGraph pauses the workflow.
4. The approval request is persisted.
5. Manager receives the pending approval.
6. Manager approves or rejects.
7. Backend verifies the manager's authorization.
8. LangGraph resumes from its checkpoint.
9. Approved operations execute.
10. The final result is persisted and returned.

Requirements:
- Persistent checkpoints using PostgreSQL.
- Approval status management.
- Approval history.
- Rejection reasons.
- Workflow resumption.
- Protection against duplicate execution.
- Audit logging.
- Timeout and failure handling.

Do not rely on in-memory workflow state.

---

## 9. Authentication and Authorization

Implement complete authentication APIs.

Required endpoints:
- POST /api/v1/auth/signup
- POST /api/v1/auth/login
- POST /api/v1/auth/refresh
- POST /api/v1/auth/logout
- GET /api/v1/auth/me
- POST /api/v1/auth/forgot-password
- POST /api/v1/auth/reset-password

Authentication requirements:
- JWT access tokens.
- Refresh tokens.
- Argon2 password hashing.
- Secure token handling.
- Token expiration.
- Refresh token rotation.
- Token revocation.
- Role-based authorization.

Account creation:
- Managers are provisioned by a system administrator or seed process.
- Sales Representatives are created or invited by Managers.
- Retailers can self-register or be invited by Managers.
- Public registration must never allow Manager privileges.

---

## 10. Chat and Conversation Management

Implement a complete chat API.

Required capabilities:
- Create conversations.
- List conversations.
- Retrieve conversation history.
- Delete conversations.
- Rename conversations.
- Send messages.
- Stream responses using SSE.
- Support automatic and direct agent modes.
- Persist messages and execution metadata.
- Maintain conversation ownership.
- Support follow-up questions.

Use PostgreSQL for persistent conversation history.

Use LangGraph checkpointing for workflow state.

Keep conversation history and workflow checkpoints conceptually separate.

Implement appropriate context management and memory strategies.

### Suggested APIs

- POST /api/v1/chat/conversations
- GET /api/v1/chat/conversations
- GET /api/v1/chat/conversations/{conversation_id}
- DELETE /api/v1/chat/conversations/{conversation_id}
- POST /api/v1/chat/conversations/{conversation_id}/messages
- GET /api/v1/chat/conversations/{conversation_id}/messages
- POST /api/v1/chat/conversations/{conversation_id}/stream

Design the SSE protocol to communicate:
- Message tokens.
- Agent execution updates.
- Workflow status.
- Approval-required events.
- Completion events.
- Error events.

Ensure users only access their own conversations.

---

## 11. Approval APIs

Implement endpoints for approval management.

Suggested endpoints:

- GET /api/v1/approvals
- GET /api/v1/approvals/{approval_id}
- POST /api/v1/approvals/{approval_id}/approve
- POST /api/v1/approvals/{approval_id}/reject

Only authorized Managers can approve or reject operations.

Approval APIs must safely resume the correct LangGraph execution.

---

## 12. Database Design

Use PostgreSQL as the primary source of truth.

Design normalized database models with SQLAlchemy 2.x.

Include models for:

### Identity
- users
- roles
- user invitations
- refresh tokens
- password reset tokens

### Business
- retailers
- sales representatives
- retailer assignments
- products
- product categories
- warehouses
- inventory
- orders
- order items
- sales transactions
- deliveries
- vehicles
- pricing history

### Chat
- conversations
- messages

### Agent Execution
- agent executions
- execution events
- approval requests
- audit logs

### Other
- application configuration where appropriate.

Design appropriate:
- Primary keys.
- Foreign keys.
- Unique constraints.
- Indexes.
- Relationships.
- Timestamps.
- Status fields.

Use Alembic for all database schema migrations.

Do not rely on automatic table creation in production.

Use PostgreSQL-backed LangGraph checkpointing with an appropriate persistence schema.

Avoid duplicating LangGraph checkpoint data in custom application tables.

---

## 13. Qdrant and RAG

Use Qdrant for unstructured information.

Initial document categories:
- Product descriptions.
- Product documentation.
- Company policies.
- Retailer FAQs.
- Business documentation.

Implement:
- Document ingestion.
- Text extraction.
- Chunking.
- Embedding generation.
- Vector storage.
- Semantic retrieval.
- Metadata filtering.
- Retrieval evaluation.

Use an appropriate multilingual embedding model that supports English and Arabic.

Keep embedding provider and model configuration independent from the LLM provider.

Implement metadata filtering and user authorization where document access is restricted.

Use PostgreSQL for structured information such as orders, sales, inventory, and retailer records.

The Retailer Agent should combine SQL and vector retrieval when appropriate.

---

## 14. LLM Provider Abstraction

Groq API will be the initial inference provider.

However, the application must support switching between:
- Groq.
- OpenAI.
- Ollama.
- vLLM.
- Other compatible providers where practical.

Implement a dedicated LLM provider/configuration layer.

Requirements:
- Provider selection through environment variables.
- Model selection through environment variables.
- Centralized API key management.
- Timeouts and retries.
- Rate-limit handling.
- Structured output support.
- Tool calling support.
- Model-specific configuration.

Avoid hardcoding the Groq implementation throughout the agents.

Do not assume all providers support identical model capabilities.

---

## 15. Background Tasks and Redis

Implement a hybrid execution architecture.

### Short-running operations
Execute through FastAPI's asynchronous application flow.

### Long-running operations
Use Celery workers and Redis.

Examples:
- Large forecasting jobs.
- Large route optimization jobs.
- Long-running multi-agent workflows.
- Document ingestion.
- Batch processing.

Requirements:
- Task status tracking.
- Retry policies.
- Failure handling.
- Idempotency.
- Background execution monitoring.

Do not block FastAPI request workers with long-running business operations.

Ensure approval workflows can resume after a worker restart.

---

## 16. Observability

### Langfuse Cloud

Integrate Langfuse for:
- LLM traces.
- Agent execution traces.
- LangGraph node visibility where supported.
- Prompt tracking.
- Token usage.
- Cost tracking.
- Latency.
- Errors.
- Model evaluation.

Use the supported LangChain/LangGraph integration or instrumentation appropriate to the installed versions.

### Prometheus

Expose application metrics.

Monitor:
- API request count.
- API latency.
- Error rates.
- Active requests.
- Background task execution.
- Agent execution duration.
- Agent failure rates.
- Database connection health.
- Redis health.

### Grafana

Provide dashboards for:
- Backend API performance.
- Infrastructure health.
- Background workers.
- Agent execution metrics.
- System resource utilization.

### Logging and Tracing

Implement:
- Structured JSON logs.
- Correlation IDs.
- Request IDs.
- Error context.
- Distributed tracing where appropriate.

Never log passwords, authentication tokens, or sensitive business information.

Langfuse will be cloud-hosted. Prometheus and Grafana will run locally in Docker Compose.

---

## 17. Synthetic Data Generation

Create a dedicated data generation and seeding module.

Generate realistic datasets for:
- Products.
- Product categories.
- Retailers.
- Sales representatives.
- Retailer assignments.
- Historical sales.
- Orders.
- Inventory.
- Warehouses.
- Pricing.
- Delivery locations.
- Vehicles.

Requirements:
- Realistic relationships.
- Consistent foreign keys.
- Meaningful historical sales patterns.
- Seasonal demand patterns.
- Products with different inventory levels.
- Retailers with different purchasing behaviors.
- Reproducible random seeds.
- Separate development/demo seed commands.

Include demo users for each role with clearly documented development-only credentials.

Never include production credentials in the repository.

---

## 18. Frontend Applications

Build two independent frontend implementations.

### Streamlit

Provide:
- Login and registration screens.
- Chat interface.
- Conversation history.
- Automatic/direct agent selection.
- Agent execution status.
- Approval management.
- Manager dashboard.
- Forecasting charts.
- Inventory dashboards.
- Route visualization.
- Pricing analytics.
- Retailer views.

### React / Next.js

Provide a separate frontend using the same FastAPI backend.

Implement:
- Authentication.
- Role-aware navigation.
- Chat interface.
- SSE streaming.
- Conversation history.
- Agent selection.
- Approval screens.
- Business dashboards.
- Charts and data visualizations.

Do not duplicate business logic in either frontend.

Both frontends must consume the same API contracts.

---

## 19. Docker and Deployment

Use Docker Compose to orchestrate the application.

Expected services include:
- FastAPI backend.
- Celery worker.
- Celery scheduler if needed.
- Streamlit frontend.
- React/Next.js frontend.
- PostgreSQL.
- Qdrant.
- Redis.
- Prometheus.
- Grafana.

Langfuse Cloud is external and should not be deployed locally.

Requirements:
- Individual Dockerfiles where appropriate.
- Persistent volumes.
- Health checks.
- Restart policies.
- Internal service networking.
- Environment variables.
- `.env.example`.
- Database initialization and migrations.
- Service dependency management.
- Graceful shutdown.

Create separate development and production Docker configurations where appropriate.

Never commit `.env` files containing real credentials.

---

## 20. Project Structure

Design a clean project structure with clear boundaries.

A suggested starting structure:

project-root/
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── auth/
│   │   ├── users/
│   │   ├── chat/
│   │   ├── approvals/
│   │   ├── business/
│   │   ├── agents/
│   │   │   ├── orchestrator/
│   │   │   ├── forecasting/
│   │   │   ├── inventory/
│   │   │   ├── routing/
│   │   │   ├── pricing/
│   │   │   └── retailer/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── db/
│   │   ├── workers/
│   │   ├── observability/
│   │   └── main.py
│   ├── migrations/
│   ├── tests/
│   └── Dockerfile
│
├── frontend/
│   ├── streamlit/
│   └── web/
│
├── infrastructure/
│   ├── docker/
│   ├── prometheus/
│   └── grafana/
│
├── scripts/
│   ├── seed_database.py
│   └── generate_synthetic_data.py
│
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── database/
│   └── development/
│
├── docker-compose.yml
├── docker-compose.dev.yml
├── .env.example
├── .gitignore
└── README.md

This structure is a starting point, not a restriction. Improve it when justified, while maintaining modular boundaries.

---

## 21. Testing and Quality

Implement a comprehensive testing strategy.

### Unit tests
- Business logic.
- Forecasting.
- Inventory calculations.
- Pricing rules.
- Route optimization.
- Authorization policies.

### Integration tests
- FastAPI endpoints.
- PostgreSQL repositories.
- Authentication.
- Qdrant retrieval.
- Celery task execution.
- LangGraph workflows.

### Agent tests
- Intent routing.
- Agent tool execution.
- Multi-agent coordination.
- Structured outputs.
- Error handling.
- Approval and rejection.
- Workflow resumption.

### Security tests
- Unauthorized access.
- Cross-user data access.
- Role escalation.
- Invalid tokens.
- Approval authorization.
- Tool permission boundaries.

Use pytest and appropriate test fixtures.

External LLM calls should be mocked in unit tests. Provide separate integration tests that can run against configured real providers.

Do not mark tests as passing without actually executing them.

---

## 22. Documentation

Create a comprehensive README containing:

- Project overview.
- Architecture diagram.
- Technology stack.
- Main features.
- Repository structure.
- Prerequisites.
- Environment configuration.
- Docker setup.
- Database migrations.
- Synthetic data generation.
- Running the application.
- API documentation.
- Frontend access.
- Observability setup.
- Testing instructions.
- Troubleshooting.

Also provide:
- System architecture diagrams.
- Database ER diagram.
- Agent interaction diagram.
- LangGraph workflow diagram.
- API documentation.
- Environment variable reference.

---

## 23. Engineering Standards

Follow these principles throughout the project:

1. Clean Architecture and separation of concerns.
2. SOLID principles where appropriate.
3. Dependency injection.
4. Strong typing.
5. Pydantic validation.
6. Async programming where beneficial.
7. Centralized exception handling.
8. Structured logging.
9. Secure secrets management.
10. Database transaction management.
11. Idempotent business operations.
12. Reusable services.
13. Consistent API responses.
14. Versioned APIs.
15. Comprehensive testing.

Avoid:
- Monolithic Python files.
- Duplicated business logic.
- Hardcoded credentials.
- Unrestricted SQL tools.
- Unnecessary LLM calls.
- In-memory-only persistence.
- Fake integrations.
- Placeholder implementations presented as completed features.
- Unnecessary microservices.
- Unnecessary abstraction layers.

---

## 24. Implementation Instructions

I want a full implementation rather than a sequence of isolated tutorials.

Follow this execution strategy:

### Step 1: Architecture
Before implementation:
- Analyze all requirements.
- Design the complete architecture.
- Identify service boundaries.
- Design the database schema.
- Define API contracts.
- Define agent interfaces.
- Define execution and approval workflows.
- Document important architectural decisions.

### Step 2: Complete Application Implementation
Implement the complete application and all required integrations.

You may organize implementation internally into phases, but the objective is the complete working application.

Do not stop after generating a project skeleton.

### Step 3: Integration
Ensure all components communicate correctly:
- Both frontends with FastAPI.
- FastAPI with LangGraph.
- LangGraph with specialized agents.
- Agents with PostgreSQL and Qdrant.
- FastAPI with Redis and Celery.
- Application with Langfuse.
- Application metrics with Prometheus.
- Prometheus with Grafana.

### Step 4: Validation
Run:
- Database migrations.
- Unit tests.
- Integration tests.
- API tests.
- Agent workflow tests.
- Docker Compose validation.
- Application health checks.

Fix issues discovered during validation.

### Step 5: Final Deliverables
Provide:
- Complete source code.
- Docker Compose configuration.
- Database migrations.
- Synthetic data generators.
- Environment template.
- Tests.
- Architecture documentation.
- API documentation.
- Setup instructions.

---

## 25. Important Final Requirements

- Treat this as a serious portfolio-level AI engineering project.
- Prioritize maintainability, security, correctness, and observability.
- Use real integrations with the specified technologies.
- Keep the application runnable locally using Docker Compose.
- Ensure that all three roles work correctly.
- Ensure both frontend applications use the same backend.
- Ensure approval workflows persist across restarts.
- Ensure agents cannot bypass business permissions.
- Ensure the LLM provider can be changed through configuration.
- Ensure all business-changing operations are auditable.
- Use synthetic data for the initial demonstration.
- Do not introduce Kubernetes or unnecessary external services.

If a technical detail is unspecified, make a sensible engineering decision, document it, and proceed rather than repeatedly asking for minor decisions.

If a requested integration requires credentials, provide the correct environment variables and setup instructions instead of pretending the integration is working.

**The final objective is a complete, runnable, well-structured Multi-Agent Retail & Distribution Management Platform that demonstrates strong skills in Agentic AI, Backend Engineering, Data Engineering, and AI Infrastructure.**

---

## IMPLEMENTATION_STATUS

### Overall
The platform is implemented end-to-end in source form: FastAPI backend, five specialised agents, LangGraph HITL approval flow, PostgreSQL/Redis/Qdrant integrations, Celery jobs, Prometheus/Grafana assets, Streamlit UI, Next.js UI, Docker Compose stack, migrations, synthetic seeder, tests, and documentation.

### What was executed/verified in this environment
- Backend test suite executed with Python 3.12 (`.venv312`): `pytest tests -q --no-header -p no:warnings` -> **38 passed**.
- Alembic migration SQL rendered offline successfully (`alembic upgrade head --sql`) after migration setup.
- Synthetic seeder executed and verified idempotent on a local SQLite smoke DB (`python -m scripts.seed --reset` then rerun; counts remained stable: users=3, retailers=8, products=24, sales_transactions=12960, orders=12).
- Streamlit frontend modules compile-checked (`python -m py_compile app.py api_client.py`).

### What could not be executed here (environment limits)
- Docker/Docker Compose runtime validation could not be executed because no Docker CLI/daemon is available in this environment. Compose files, Dockerfiles, health checks and service wiring were created, but container startup/health checks were not runtime-validated here.
- Next.js dependency install/build could not be executed because Node/npm are not installed in this environment. The Next.js source, TypeScript config and Docker build definition were created.

### Integration notes / explicit setup requirements
- Real LLM calls require provider credentials (`GROQ_API_KEY` / `OPENAI_API_KEY` / local Ollama or vLLM endpoint) and `LLM_PROVIDER` selection. With `LLM_PROVIDER=none` or missing keys, deterministic routing/agents still work.
- Langfuse Cloud tracing requires `LANGFUSE_ENABLED=true` plus `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY`; tracing is disabled otherwise.
- SMTP delivery requires `EMAIL_BACKEND=smtp` and SMTP credentials; default is safe console logging.
- Qdrant/Redis/PostgreSQL are wired for Docker Compose; local runs need reachable services or explicit local URLs.

## COMPLETED_MILESTONES

- **M1 - Architecture & foundations:** project structure, settings/config, logging, middleware, error envelope, metrics, health/readiness, security primitives.
- **M2 - Data layer:** SQLAlchemy models (identity/business/chat/agent/config), repositories, async session management, Alembic env + initial migration.
- **M3 - Auth/RBAC:** JWT access/refresh, Argon2 passwords, signup/login/refresh/logout/me/reset/invitation flows, role guards, ownership scoping, audit logging.
- **M4 - Agent layer:** forecasting (XGBoost + fallback), inventory, routing (OR-Tools), pricing, retailer (Qdrant RAG + scoped SQL), deterministic intent router, orchestrator.
- **M5 - HITL workflow:** LangGraph approval graph with `interrupt()`/`Command(resume=...)`, persistent approvals, approve/reject endpoints, single-execution guard, expiry handling.
- **M6 - Chat/business APIs:** conversations/messages/SSE, executions/events, approvals, business read APIs, analytics dashboard, jobs API.
- **M7 - Background jobs:** Celery app/worker/beat config, approval expiry/index refresh/delivery planning tasks, job status endpoint.
- **M8 - RAG/knowledge:** curated multilingual Markdown documents, Qdrant indexing/retrieval with deterministic local lexical fallback.
- **M9 - Frontends:** Streamlit app + API client; Next.js app (App Router) with auth, dashboard, chat/SSE, approvals, retailers, inventory, orders, deliveries, audit, jobs.
- **M10 - Ops/docs:** Dockerfiles, docker-compose + dev override, Prometheus/Grafana provisioning, root seeder wrappers, README and docs (architecture/API/database/development).

## FILES_CREATED

### Root / ops
- `.gitignore`, `.env.example`, `README.md`, `docker-compose.yml`, `docker-compose.dev.yml`
- `scripts/__init__.py`, `scripts/seed_database.py`, `scripts/generate_synthetic_data.py`
- `infrastructure/prometheus/prometheus.yml`, `infrastructure/prometheus/alerts.yml`
- `infrastructure/grafana/provisioning/datasources/prometheus.yml`
- `infrastructure/grafana/provisioning/dashboards/dashboard.yml`
- `infrastructure/grafana/provisioning/dashboards/json/distrimind-overview.json`

### Backend
- `backend/pyproject.toml`, `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/alembic.ini`
- `backend/Dockerfile`, `backend/docker-entrypoint.sh`, `backend/.dockerignore`
- `backend/migrations/env.py`, `backend/migrations/script.py.mako`, `backend/migrations/versions/0001_initial_schema.py`
- `backend/scripts/__init__.py`, `backend/scripts/seed.py`
- `backend/documents/policies/{returns,delivery,pricing,credit}.md`
- `backend/documents/faqs/{ordering,accounts}.md`
- `backend/documents/products/catalogue_guide.md`
- `backend/documents/business/about_distrimind.md`
- `backend/app/main.py`
- `backend/app/api/{__init__.py,health.py}` and `backend/app/api/v1/{__init__.py,router.py}`
- `backend/app/core/{__init__,config,enums,exceptions,schemas,error_handlers,logging,middleware,metrics,redis,security,time,llm,email}.py`
- `backend/app/db/{__init__,base,session}.py` and `backend/app/db/models/{__init__,identity,business,chat,agent,config}.py`
- `backend/app/repositories/{__init__,base,users,business,chat,executions,approvals,audit}.py`
- `backend/app/auth/{__init__,roles,permissions,schemas,service,dependencies,router,authorization}.py`
- `backend/app/users/{__init__,schemas,service,router}.py`
- `backend/app/services/{__init__,analytics_service,forecasting_service,inventory_service,pricing_service,routing_service,geo,retailer_service}.py`
- `backend/app/services/rag/{__init__,service}.py`
- `backend/app/agents/{__init__,schemas,parameters,helpers,registry,executor,checkpointer}.py`
- `backend/app/agents/orchestrator/{__init__,graph}.py`
- `backend/app/agents/llm/{__init__,intent}.py`
- `backend/app/agents/forecasting/{__init__,agent,schemas}.py`
- `backend/app/agents/inventory/{__init__,agent}.py`
- `backend/app/agents/routing/{__init__,agent}.py`
- `backend/app/agents/pricing/{__init__,agent}.py`
- `backend/app/agents/retailer/{__init__,agent}.py`
- `backend/app/chat/{__init__,schemas,service,router}.py`
- `backend/app/approvals/{__init__,service,router}.py`
- `backend/app/business/{__init__,schemas,router,analytics_router}.py`
- `backend/app/workers/{__init__,celery_app,tasks,router}.py`
- `backend/app/observability/{__init__,langfuse}.py`
- `backend/tests/{__init__,conftest,test_auth,test_agents,test_approvals,test_chat,test_security}.py` plus test package init files.

### Frontends
- `frontend/streamlit/{api_client.py,app.py,requirements.txt,Dockerfile,.dockerignore,.env.example,.streamlit/config.toml}`
- `frontend/web/{package.json,tsconfig.json,next.config.mjs,postcss.config.mjs,tailwind.config.ts,next-env.d.ts,Dockerfile,.dockerignore,.env.example}`
- `frontend/web/app/{layout.tsx,page.tsx,globals.css,login/page.tsx,register/page.tsx}`
- `frontend/web/app/(app)/{layout.tsx,dashboard/page.tsx,chat/page.tsx,approvals/page.tsx,retailers/page.tsx,orders/page.tsx,inventory/page.tsx,deliveries/page.tsx,audit/page.tsx,jobs/page.tsx}`
- `frontend/web/components/{AuthProvider.tsx,Sidebar.tsx,Charts.tsx,ui.tsx}`
- `frontend/web/lib/{api.ts,types.ts,format.ts,roles.ts}`
- `frontend/web/public/.gitkeep`

### Documentation
- `docs/architecture/README.md`, `docs/architecture/decisions.md`
- `docs/api/README.md`, `docs/database/README.md`, `docs/development/README.md`

## ORPHANS & PENDING

None. All source deliverables from this blueprint are present. Environment-only validation limits (no Docker daemon, no Node runtime in the build environment) and optional external credential setup are recorded in `IMPLEMENTATION_STATUS`; neither is a source gap.
