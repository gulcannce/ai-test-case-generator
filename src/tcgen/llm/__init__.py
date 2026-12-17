"""LLM provider layer. Use `get_client()` instead of importing providers directly."""

from __future__ import annotations

import os

from tcgen.llm.base import BaseLLMClient, LLMError
from tcgen.llm.mock_client import MockLLMClient

PROVIDERS = ("mock", "anthropic", "openai")


def get_client(provider: str | None = None, model: str | None = None) -> BaseLLMClient:
    """Build a client from an explicit provider name or the `LLM_PROVIDER` env var.

    Defaults to `mock` so that a fresh clone works with no API key.
    """
    name = (provider or os.getenv("LLM_PROVIDER") or "mock").strip().lower()
    if name == "mock":
        return MockLLMClient()
    if name == "anthropic":
        from tcgen.llm.anthropic_client import AnthropicClient

        return AnthropicClient(model=model)
    if name == "openai":
        from tcgen.llm.openai_client import OpenAIClient

        return OpenAIClient(model=model)
    raise LLMError(f"Unknown LLM_PROVIDER {name!r}. Choose one of: {', '.join(PROVIDERS)}")


__all__ = ["PROVIDERS", "BaseLLMClient", "LLMError", "MockLLMClient", "get_client"]
