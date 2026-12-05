"""Central application configuration.

All runtime configuration is environment driven (12-factor). The module exposes a
cached :func:`get_settings` accessor so that every layer (API, agents, workers,
tests) reads the same validated configuration object.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["development", "test", "production", "demo"]
LLMProvider = Literal["groq", "openai", "ollama", "vllm", "none"]
EmbeddingProvider = Literal["fastembed", "openai"]
EmailBackend = Literal["console", "smtp"]
CheckpointerBackend = Literal["postgres", "memory"]

_INSECURE_SECRET_MARKERS = ("change-me", "changeme", "secret", "dev-only")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "DistriMind"
    app_env: Environment = "development"
    app_version: str = "1.0.0"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    log_json: bool = True
    cors_origins: str = "http://localhost:3000,http://localhost:8501"
    trusted_hosts: str = "*"

    # Security
    secret_key: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    password_reset_expire_minutes: int = 30
    invitation_expire_hours: int = 72
    auth_expose_reset_token: bool = False
    frontend_url: str = "http://localhost:3000"

    # Database
    database_url: str = "postgresql+asyncpg://distrimind:distrimind@localhost:5432/distrimind"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle_seconds: int = 1800
    db_echo: bool = False
    checkpointer_backend: CheckpointerBackend = "postgres"
    checkpointer_schema: str = "langgraph"

    # Redis / Celery
    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_task_always_eager: bool = False
    celery_task_time_limit_seconds: int = 1800
    celery_task_soft_time_limit_seconds: int = 1500

    # Qdrant / RAG
    rag_enabled: bool = True
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "distrimind_documents"
    embedding_provider: EmbeddingProvider = "fastembed"
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dim: int = 384
    embedding_batch_size: int = 64
    rag_top_k: int = 6
    rag_chunk_size: int = 900
    rag_chunk_overlap: int = 150
    documents_path: str = "./documents"

    # LLM provider
    llm_provider: LLMProvider = "groq"
    llm_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.1
    llm_timeout_seconds: int = 45
    llm_max_retries: int = 2
    llm_narrate_responses: bool = False
    groq_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    ollama_base_url: str = "http://localhost:11434"
    vllm_base_url: str | None = None
    vllm_api_key: str | None = None

    # Langfuse
    langfuse_enabled: bool = False
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "https://cloud.langfuse.com"

    # Email
    email_backend: EmailBackend = "console"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "no-reply@distrimind.local"
    smtp_use_tls: bool = True

    # Business rules
    default_forecast_horizon_days: int = 30
    forecast_lookback_days: int = 365
    forecast_min_history_days: int = 21
    default_lead_time_days: int = 7
    service_level_z: float = 1.65
    holding_cost_rate: float = 0.20
    stockout_cost_rate: float = 0.50
    target_margin_pct: float = 0.30
    min_margin_pct: float = 0.12
    max_price_change_pct: float = 0.15
    routing_max_stops: int = 25
    default_vehicle_capacity: int = 200

    # Workflow / chat
    approval_expiry_minutes: int = 1440
    conversation_context_messages: int = 20
    conversation_context_max_chars: int = 12000
    stream_poll_interval_seconds: float = 0.3

    # Synthetic data
    seed_random_seed: int = 42
    seed_demo_users: bool = True
    seed_sales_history_days: int = 540
    seed_num_retailers: int = 40
    seed_num_products: int = 60

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        level = value.upper()
        if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError(f"Unsupported log level: {value}")
        return level

    @field_validator("secret_key")
    @classmethod
    def _secret_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("SECRET_KEY must not be empty")
        return value

    @model_validator(mode="after")
    def _production_safety(self) -> "Settings":
        if self.app_env == "production":
            lowered = self.secret_key.lower()
            if any(marker in lowered for marker in _INSECURE_SECRET_MARKERS) or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be a strong, non-default value in production")
            if "*" in self.cors_origin_list:
                raise ValueError("CORS_ORIGINS must not contain '*' in production")
        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [item.strip() for item in self.trusted_hosts.split(",") if item.strip()]

    @property
    def postgres_dsn(self) -> str:
        """Plain libpq DSN used by psycopg / LangGraph checkpointing."""
        dsn = re.sub(r"^postgresql\+[a-z0-9]+://", "postgresql://", self.database_url)
        return dsn

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def llm_configured(self) -> bool:
        if self.llm_provider == "none":
            return False
        if self.llm_provider == "groq":
            return bool(self.groq_api_key)
        if self.llm_provider == "openai":
            return bool(self.openai_api_key)
        if self.llm_provider == "ollama":
            return bool(self.ollama_base_url)
        if self.llm_provider == "vllm":
            return bool(self.vllm_base_url)
        return False

    @property
    def langfuse_configured(self) -> bool:
        return self.langfuse_enabled and bool(self.langfuse_public_key) and bool(self.langfuse_secret_key)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Test helper to reload configuration after environment changes."""
    get_settings.cache_clear()
