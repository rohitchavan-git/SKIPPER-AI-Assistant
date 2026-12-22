"""Any OpenAI-compatible chat endpoint, streamed over server-sent events with httpx.

Covers OpenAI, Groq, OpenRouter, Gemini (its OpenAI-compatible endpoint),
Ollama and LM Studio. FRIDAY_BASE_URL points `openai:` at any other
compatible server (vLLM, a proxy...).
"""

from __future__ import annotations

import json
import os
from typing import Iterator

from .base import ProviderError

VENDORS = {
    # vendor: (base URL, needs a key, default model)
    "openai": ("https://api.openai.com/v1", True, ""),
    "groq": ("https://api.groq.com/openai/v1", True, ""),
    "openrouter": ("https://openrouter.ai/api/v1", True, ""),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", True, ""),
    "ollama": ("http://localhost:11434/v1", False, "llama3.2"),
    "lmstudio": ("http://localhost:1234/v1", False, "local-model"),
}


class OpenAICompatProvider:
    def __init__(self, vendor: str, model: str, api_key: str | None) -> None:
        import httpx

        base, needs_key, default_model = VENDORS[vendor]
        if vendor == "openai" and os.environ.get("FRIDAY_BASE_URL"):
            base, needs_key = os.environ["FRIDAY_BASE_URL"].rstrip("/"), False
        if vendor == "ollama" and os.environ.get("OLLAMA_HOST"):
            host = os.environ["OLLAMA_HOST"].rstrip("/")
            base = (host if host.startswith("http") else f"http://{host}") + "/v1"
        self.model = model or default_model
        if not self.model:
            raise ProviderError(f"say which {vendor} model to use, for example --model {vendor}:<model name>")
        if needs_key and not api_key:
            from ..config import KEY_ENV

            raise ProviderError(f"{vendor} needs {KEY_ENV[vendor]} (in the environment or a .env file)")
        self.vendor = vendor
        self.base = base
        self.key = api_key
        self.name = f"{vendor}:{self.model}"
        self.http = httpx.Client(timeout=httpx.Timeout(60.0, connect=5.0))
        self.httpx = httpx

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}] + messages,
            "stream": True,
        }
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        if self.vendor == "openrouter":
            headers["X-Title"] = "friday-assistant"
        try:
            with self.http.stream("POST", f"{self.base}/chat/completions", json=body, headers=headers) as r:
                if r.status_code != 200:
                    detail = r.read().decode("utf-8", "replace")
                    try:
                        detail = json.loads(detail).get("error", {}).get("message", detail)
                    except (ValueError, AttributeError):
                        pass
                    hint = " Check the key." if r.status_code in (401, 403) else ""
                    raise ProviderError(f"{self.vendor} returned HTTP {r.status_code}: {str(detail)[:160]}.{hint}")
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError:
                        continue
                    for choice in chunk.get("choices") or []:
                        text = (choice.get("delta") or {}).get("content")
                        if text:
                            yield text
        except self.httpx.ConnectError as e:
            where = "Is Ollama running? (ollama serve)" if self.vendor == "ollama" else "Check the internet connection."
            raise ProviderError(f"Can't reach {self.vendor}. {where}") from e
        except self.httpx.TimeoutException as e:
            raise ProviderError(f"{self.vendor} took too long to answer.") from e
