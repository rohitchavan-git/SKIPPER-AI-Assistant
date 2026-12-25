"""Any OpenAI-compatible chat endpoint, streamed over server-sent events with httpx.

Covers OpenAI, Groq, OpenRouter, Gemini (its OpenAI-compatible endpoint),
Ollama and LM Studio. SKIPPER_BASE_URL points `openai:` at any other
compatible server (vLLM, a proxy...).

`openai` with no model uses DEFAULT_OPENAI_MODEL. Screen steps send the
screenshot as an image and ask for JSON matching the step schema
(structured output), so the model needs image input.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Iterator

from .base import ProviderError, parse_json_object
from ..config import setting

DEFAULT_OPENAI_MODEL = "gpt-6.3-astra"

VENDORS = {
    # vendor: (base URL, needs a key, default model)
    "openai": ("https://api.openai.com/v1", True, DEFAULT_OPENAI_MODEL),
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
        if vendor == "openai" and setting("BASE_URL"):
            base, needs_key = setting("BASE_URL").rstrip("/"), False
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

    def _headers(self) -> dict:
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        if self.vendor == "openrouter":
            headers["X-Title"] = "skipper-ai-assistant"
        return headers

    def _http_error(self, status: int, raw: bytes) -> ProviderError:
        detail = raw.decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("error", {}).get("message", detail)
        except (ValueError, AttributeError):
            pass
        hint = " Check the key." if status in (401, 403) else ""
        if status == 404 and "model" in str(detail).lower():
            hint = f" Pick another with --model {self.vendor}:<model name>."
        return ProviderError(f"{self.vendor} returned HTTP {status}: {str(detail)[:160]}.{hint}")

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        url = f"data:{mime};base64," + base64.b64encode(image).decode("ascii")
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": url, "detail": "high"}},
                ]},
            ],
            "response_format": {"type": "json_schema", "json_schema": {"name": "screen_step", "strict": True, "schema": schema}},
        }
        try:
            r = self.http.post(f"{self.base}/chat/completions", json=body, headers=self._headers(),
                               timeout=self.httpx.Timeout(120.0, connect=5.0))
        except self.httpx.ConnectError as e:
            raise ProviderError(f"Can't reach {self.vendor}.") from e
        except self.httpx.TimeoutException as e:
            raise ProviderError(f"{self.vendor} took too long to answer.") from e
        if r.status_code != 200:
            raise self._http_error(r.status_code, r.content)
        try:
            message = r.json()["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"{self.vendor} sent an answer I can't read.") from e
        if message.get("refusal"):
            raise ProviderError(f"{self.vendor} declined: {str(message['refusal'])[:160]}")
        return parse_json_object(message.get("content") or "", self.vendor)

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}] + messages,
            "stream": True,
        }
        try:
            with self.http.stream("POST", f"{self.base}/chat/completions", json=body, headers=self._headers()) as r:
                if r.status_code != 200:
                    raise self._http_error(r.status_code, r.read())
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
