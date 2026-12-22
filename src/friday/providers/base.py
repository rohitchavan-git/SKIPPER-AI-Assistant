from __future__ import annotations

from typing import Iterator, Protocol


class ProviderError(RuntimeError):
    """A model call failed. The message is meant for the user: what went wrong
    and how to fix it, never a key."""


class Provider(Protocol):
    name: str

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        """Yield the reply as text deltas, as soon as each arrives."""
        ...

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        """One screen step: instructions, a prompt and a screenshot in; one JSON
        object matching `schema` out. Raises ProviderError when it can't."""
        ...


def parse_json_object(text: str, who: str) -> dict:
    """The JSON object in a model's answer, tolerating a code fence around it."""
    import json

    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):] if "{" in t else t
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end < start:
        raise ProviderError(f"{who} didn't answer with a step I can read.")
    try:
        obj = json.loads(t[start : end + 1])
    except ValueError as e:
        raise ProviderError(f"{who} answered with broken JSON.") from e
    if not isinstance(obj, dict):
        raise ProviderError(f"{who} didn't answer with a step I can read.")
    return obj
