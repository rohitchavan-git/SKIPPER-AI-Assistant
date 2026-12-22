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
