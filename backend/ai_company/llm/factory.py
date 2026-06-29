"""Build the configured LLM provider, with safe fallback to mock."""

from __future__ import annotations

from ..config import get_settings
from ..observability.logging import get_logger
from .base import LLMProvider
from .mock_provider import MockProvider

log = get_logger(__name__)


def get_llm() -> LLMProvider:
    s = get_settings()
    provider = s.resolved_provider()
    try:
        if provider == "openai":
            from .openai_provider import OpenAIProvider

            return OpenAIProvider(s.openai_api_key, s.llm_model, s.llm_temperature)
        if provider == "anthropic":
            from .anthropic_provider import AnthropicProvider

            return AnthropicProvider(s.anthropic_api_key, s.llm_model, s.llm_temperature)
        if provider == "ollama":
            from .ollama_provider import OllamaProvider

            return OllamaProvider(s.ollama_url, s.ollama_model, s.llm_temperature)
    except Exception as exc:  # SDK missing / bad key -> degrade gracefully
        log.warning("llm_provider_init_failed", provider=provider, error=str(exc))
    return MockProvider(temperature=s.llm_temperature)
