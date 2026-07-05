"""LLM model factory — provider-agnostic.

Agents ask for `smart_model()` / `fast_model()` and never import a provider
directly, so switching Gemini <-> Claude is a config change (the "google:..."
model strings in settings), not a code change. Models are cached singletons.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_ai.models import Model

from app.config import settings


@lru_cache
def build_model(model_str: str) -> Model:
    provider, _, name = model_str.partition(":")
    if provider == "google":
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        return GoogleModel(name, provider=GoogleProvider(api_key=settings.gemini_api_key))
    if provider == "groq":
        from pydantic_ai.models.groq import GroqModel
        from pydantic_ai.providers.groq import GroqProvider

        return GroqModel(name, provider=GroqProvider(api_key=settings.groq_api_key))
    if provider == "anthropic":
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        return AnthropicModel(name, provider=AnthropicProvider(api_key=settings.anthropic_api_key))
    raise ValueError(f"Unsupported model provider {provider!r} in {model_str!r}")


def smart_model() -> Model:
    return build_model(settings.llm_model_smart)


def fast_model() -> Model:
    return build_model(settings.llm_model_fast)


def _settings_for(model_str: str) -> dict:
    """Provider-aware model settings. temperature=0 everywhere for deterministic
    routing/answers; the Gemini-only `thinking_budget=0` (a latency win) is added
    only for google models so it never leaks to Groq/others."""
    s: dict = {"temperature": 0.0}
    if model_str.startswith("google:"):
        s["google_thinking_config"] = {"thinking_budget": 0}
    elif model_str.startswith("groq:"):
        # GPT-OSS are reasoning models; "low" effort cuts chain-of-thought tokens
        # (and latency) sharply. Our tasks are grounded extraction, not puzzles.
        s["groq_reasoning_effort"] = "low"
    return s


def fast_settings() -> dict:
    return _settings_for(settings.llm_model_fast)


def smart_settings() -> dict:
    return _settings_for(settings.llm_model_smart)
