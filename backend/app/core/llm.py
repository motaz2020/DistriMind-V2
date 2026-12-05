"""Provider-independent LLM factory.

Agents depend on this module, never on a concrete provider SDK. Switching the
provider is a configuration change only. When no provider is configured the
orchestrator degrades gracefully to deterministic routing and narration.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class LLMConfigurationError(Exception):
    pass


def get_chat_model(
    *,
    temperature: float | None = None,
    model: str | None = None,
    settings: Settings | None = None,
    max_tokens: int | None = None,
) -> BaseChatModel | None:
    """Build a chat model for the configured provider.

    Returns ``None`` when LLM_PROVIDER=none or when the selected provider has no
    credentials/endpoint. Callers must treat this as "LLM features disabled".
    """
    cfg = settings or get_settings()
    provider = cfg.llm_provider
    if provider == "none":
        return None

    temp = cfg.llm_temperature if temperature is None else temperature
    model_name = model or cfg.llm_model
    common: dict[str, Any] = {
        "model": model_name,
        "temperature": temp,
        "timeout": cfg.llm_timeout_seconds,
        "max_retries": cfg.llm_max_retries,
    }
    if max_tokens is not None:
        common["max_tokens"] = max_tokens

    if provider == "groq":
        if not cfg.groq_api_key:
            logger.warning("llm_not_configured", provider=provider, reason="missing GROQ_API_KEY")
            return None
        from langchain_groq import ChatGroq

        return ChatGroq(api_key=cfg.groq_api_key, **common)

    if provider == "openai":
        if not cfg.openai_api_key:
            logger.warning("llm_not_configured", provider=provider, reason="missing OPENAI_API_KEY")
            return None
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=cfg.openai_api_key,
            base_url=cfg.openai_base_url or None,
            **common,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=model_name,
            base_url=cfg.ollama_base_url,
            temperature=temp,
            validate_model_on_init=False,
        )

    if provider == "vllm":
        if not cfg.vllm_base_url:
            logger.warning("llm_not_configured", provider=provider, reason="missing VLLM_BASE_URL")
            return None
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=cfg.vllm_api_key or "EMPTY",
            base_url=cfg.vllm_base_url,
            **common,
        )

    raise LLMConfigurationError(f"Unsupported LLM provider: {provider}")


def provider_supports_tools(settings: Settings | None = None) -> bool:
    cfg = settings or get_settings()
    return cfg.llm_provider in {"groq", "openai", "ollama", "vllm"} and cfg.llm_configured
