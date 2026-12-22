"""The brain. One `vendor:model` string picks it, as in freefall:

  anthropic:claude-opus-5-5        Claude (default), through the official Anthropic SDK
  anthropic:claude-haiku-5-5       Claude Haiku: fastest and cheapest Claude
  openai:<model>                   OpenAI
  groq:<model>                     Groq (very low latency)
  openrouter:<vendor/model>        any model on OpenRouter
  gemini:<model>                   Google Gemini (OpenAI-compatible endpoint)
  ollama:<model>                   a model running on this computer (default llama3.2)
  lmstudio:<model>                 LM Studio on this computer
  demo                             scripted replies: no key, no network

Every provider streams plain text deltas; nothing waits for the whole reply.
"""

from __future__ import annotations

from ..config import Config, split_spec
from .base import Provider, ProviderError

__all__ = ["Provider", "ProviderError", "create_provider"]


def create_provider(cfg: Config) -> Provider:
    vendor, model = split_spec(cfg.model)
    if vendor in {"anthropic", "claude"}:
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(model or "claude-opus-5-5", effort=cfg.effort)
    if vendor in {"demo", "fake"}:
        from .demo import DemoProvider

        return DemoProvider(cfg.name, cfg.title)
    from .openai_compat import VENDORS, OpenAICompatProvider

    if vendor in VENDORS:
        return OpenAICompatProvider(vendor, model, cfg.api_key(vendor))
    raise ProviderError(
        f"unknown model vendor {vendor!r}. Use anthropic, openai, groq, openrouter, gemini, ollama, lmstudio or demo."
    )
