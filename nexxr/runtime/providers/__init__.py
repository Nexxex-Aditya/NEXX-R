"""LLM provider implementations of `nexxr.contracts.llm.LLMProvider`.

`FakeProvider` (+ `text_response` / `tool_response`) is always available for tests. The
real adapters import their SDKs lazily, so importing this package never requires
`anthropic` or `openai` to be installed.
"""

from __future__ import annotations

from .fake import FakeProvider, text_response, tool_response

__all__ = ["FakeProvider", "text_response", "tool_response", "get_provider"]


def get_provider(name: str, model: str, **kwargs):
    """Construct a real provider by name ('anthropic' | 'openai'). Imports the adapter
    (and its SDK) lazily."""
    key = name.lower()
    if key == "anthropic":
        from .anthropic import AnthropicProvider

        return AnthropicProvider(model, **kwargs)
    if key in {"openai", "ollama", "vllm", "openai-compatible"}:
        from .openai import OpenAIProvider

        return OpenAIProvider(model, **kwargs)
    raise ValueError(f"unknown provider {name!r}")
