# syntax=docker/dockerfile:1
# =============================================================================
# DistriMind backend image (FastAPI API, Celery worker and Celery beat share it)
# =============================================================================

# --- Python dependency build stage ------------------------------------------
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt ./
RUN pip install --prefix=/install -r requirements.txt

# --- Runtime stage -----------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    # Native runtime libraries required by xgboost / ortools.
    FASTEMBED_CACHE_PATH=/app/.fastembed_cache

# libgomp1 is required by xgboost and onnxruntime; curl powers the healthcheck.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 distrimind

COPY --from=builder /install /usr/local

WORKDIR /app

COPY alembic.ini ./
COPY migrations ./migrations
COPY documents ./documents
COPY scripts ./scripts
COPY app ./app
COPY docker-entrypoint.sh ./docker-entrypoint.sh

# Normalize line endings for Windows-authored shells and ensure executability.
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh \
    && chmod +x /app/docker-entrypoint.sh \
    && mkdir -p /app/.fastembed_cache \
    && chown -R distrimind:distrimind /app

USER distrimind

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health/live || exit 1

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
