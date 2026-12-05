# Development guide

## Local setup (backend)

### 1. Create a Python 3.12 environment

```powershell
uv venv .venv312 --python 3.12
.\.venv312\Scripts\Activate.ps1
uv pip install -r backend/requirements-dev.txt
```

```bash
uv venv .venv312 --python 3.12
source .venv312/bin/activate
uv pip install -r backend/requirements-dev.txt
```

Use `.venv312` (Python 3.12). Python 3.15 is not compatible with the pinned ML/LangChain wheels.

### 2. Configure environment

```bash
cp .env.example .env
```

For local backend runs outside Docker, point service URLs at localhost:

```env
DATABASE_URL=postgresql+asyncpg://distrimind:distrimind@localhost:5432/distrimind
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
QDRANT_URL=http://localhost:6333
CHECKPOINTER_BACKEND=postgres
```

SQLite is supported for tests (`sqlite+aiosqlite:///...`) but PostgreSQL is the production and migration target.

### 3. Migrate and seed

```bash
cd backend
alembic upgrade head
python -m scripts.seed
# or: python ../scripts/seed_database.py
# reset: python -m scripts.seed --reset
```

### 4. Run the API

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Run a worker (optional)

```bash
cd backend
celery -A app.workers.celery_app.celery_app worker --loglevel=INFO --queues=distrimind
celery -A app.workers.celery_app.celery_app beat --loglevel=INFO
```

## Frontends

### Streamlit

```bash
uv pip install -r frontend/streamlit/requirements.txt
$env:DISTRIMIND_API_URL="http://localhost:8000/api/v1"   # PowerShell
streamlit run frontend/streamlit/app.py
```

### Next.js

```bash
cd frontend/web
npm install
cp .env.example .env.local   # optional
npm run dev
```

Set `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1` for local development.

## Docker workflows

Full stack:

```bash
docker compose up -d --build
docker compose --profile seed run --rm seed
```

Hot reload:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build
```

Useful commands:

```bash
docker compose ps
docker compose logs -f backend worker
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.seed
docker compose down -v   # destroys volumes
```

## Tests

Run all backend tests:

```bash
cd backend
..\.venv312\Scripts\python.exe -m pytest tests -q --no-header -p no:warnings
```

Targeted runs:

```bash
..\.venv312\Scripts\python.exe -m pytest tests/test_agents.py -q
..\.venv312\Scripts\python.exe -m pytest tests/test_approvals.py -q
..\.venv312\Scripts\python.exe -m pytest tests/test_security.py -q
```

Testing notes:

- External LLM calls are not required; tests run with `LLM_PROVIDER=none` and mock/fake providers where needed.
- The test DB is a local SQLite file; the checkpointer is in-memory.
- Do not report tests as passing without executing them.

## Environment variable reference

See the complete, commented template in [`.env.example`](../../.env.example). Key variables:

| Variable | Purpose |
|---|---|
| `APP_ENV` | `development` / `test` / `production` / `demo` |
| `SECRET_KEY` | JWT signing secret; must be strong in production |
| `DATABASE_URL` | Async SQLAlchemy DB URL |
| `CHECKPOINTER_BACKEND` | `postgres` (prod) or `memory` (tests) |
| `REDIS_URL`, `CELERY_*` | Redis/Celery connectivity |
| `QDRANT_URL`, `RAG_*` | Vector store and chunking |
| `LLM_PROVIDER`, `LLM_MODEL`, provider keys | LLM routing/narration |
| `LANGFUSE_*` | Optional cloud tracing |
| `SMTP_*` / `EMAIL_BACKEND` | Password reset/invitation delivery |
| `SEED_*` | Synthetic data generation |

## Troubleshooting

- **`ModuleNotFoundError` / wrong Python:** ensure `.venv312` is active.
- **Alembic cannot connect:** confirm `DATABASE_URL` and that Postgres is reachable.
- **`SECRET_KEY` error in production:** set a random 32+ char secret.
- **CORS errors in browser:** add the frontend origin to `CORS_ORIGINS`.
- **SSE stream ends immediately:** check auth token expiry and reverse-proxy buffering (`X-Accel-Buffering: no` is set by the API).
- **Celery task stays pending:** worker is not running or Redis broker URL differs.
- **Qdrant unavailable:** retailer agent falls back to lexical local search over `backend/documents`.
- **Langfuse errors:** keep `LANGFUSE_ENABLED=false` unless valid cloud keys are configured.

## Security checklist

- Never commit `.env` or credentials.
- Keep `AUTH_EXPOSE_RESET_TOKEN=false` outside local development.
- Use explicit CORS origins in production.
- Rotate `SECRET_KEY` only with a token invalidation plan.
- Review audit logs for approval and admin actions.
