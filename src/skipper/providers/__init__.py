"""The brain. One `vendor:model` string picks it:

  chatgpt                          ChatGPT on your ChatGPT plan, through OpenAI's Codex CLI (default)
  chatgpt:<model>                  the same, with a model your plan offers
  claude-code                      Claude on your Claude plan, through Claude Code (claude-opus-5-5)
  claude-code:<model>              the same, with another model your plan offers (sonnet, opus...)
  openai[:<model>]                 OpenAI with an API key (default model gpt-6.3-astra)
  anthropic:claude-opus-5-5        Claude, through the official Anthropic SDK
  groq:<model>                     Groq (very low latency)
  openrouter:<vendor/model>        any model on OpenRouter
  gemini:<model>                   Google Gemini (OpenAI-compatible endpoint)
  ollama:<model>                   a model running on this computer (default llama3.2)
  lmstudio:<model>                 LM Studio on this computer
  demo                             scripted replies: no key, no network

Every provider streams plain text deltas; nothing waits for the whole reply.
Screen control (`step`) works with chatgpt, claude-code, openai and other
OpenAI-compatible models that read images, and with demo.
"""

from __future__ import annotations

import os

from ..config import Config, split_spec
from .base import Provider, ProviderError

__all__ = ["Provider", "ProviderError", "create_provider"]


def create_provider(cfg: Config) -> Provider:
    vendor, model = split_spec(cfg.model)
    if vendor in {"chatgpt", "codex"}:
        from .chatgpt import ChatGPTProvider

        extra = cfg.codex_args
        if cfg.speed == "fastest":  # "minimal" isn't accepted by every model; "low" is
            extra = f"{extra} -c model_reasoning_effort=low".strip()
        return ChatGPTProvider(model, home=cfg.home, extra_args=extra)
    if vendor in {"claude-code", "claudecode", "cc"}:
        from .claude_code import ClaudeCodeProvider

        return ClaudeCodeProvider(model, home=cfg.home, effort="low" if cfg.speed == "fastest" else "")
    if vendor in {"anthropic", "claude"}:
        from .anthropic_provider import AnthropicProvider

        key = cfg.api_key("anthropic")  # a key in the Keychain (#18): the SDK reads it from the environment
        if key and not os.environ.get("ANTHROPIC_API_KEY"):
            os.environ["ANTHROPIC_API_KEY"] = key

        return AnthropicProvider(model or "claude-opus-5-5", effort=cfg.effort)
    if vendor in {"demo", "fake"}:
        from .demo import DemoProvider

        return DemoProvider(cfg.name, cfg.title)
    from .openai_compat import VENDORS, OpenAICompatProvider

    if vendor in VENDORS:
        return OpenAICompatProvider(vendor, model, cfg.api_key(vendor))
    raise ProviderError(
        f"unknown model vendor {vendor!r}. Use chatgpt, claude-code, openai, anthropic, groq, openrouter, gemini, ollama, lmstudio or demo."
    )
