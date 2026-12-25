"""Claude through the official Anthropic SDK, streamed.

Credentials come from the SDK's usual chain: ANTHROPIC_API_KEY, or a
browser sign-in made with `ant auth login`. Replies use adaptive thinking at
a low effort (spoken chat does not need deep reasoning, and low effort keeps
the first word quick), and server-side refusal fallbacks (`fallbacks:
"default"`), so a request a model declines is retried on its fallback model
inside the same call.
"""

from __future__ import annotations

from typing import Iterator

from .base import ProviderError

# Older models that reject output_config.effort.
_NO_EFFORT = ("claude-3", "claude-haiku-4", "claude-sonnet-4-5", "claude-opus-4-1", "claude-opus-4-0", "claude-sonnet-4-0")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
NO_CREDENTIALS = (
    "No Claude credentials found. Sign in with `ant auth login` (brew install anthropics/tap/ant), "
    "or set ANTHROPIC_API_KEY. To try without a key: skipper --demo"
)


class AnthropicProvider:
    def __init__(self, model: str = "claude-opus-5-5", effort: str = "low", max_tokens: int = 16000) -> None:
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise ProviderError("Claude needs its SDK: pip install 'skipper-ai-assistant[claude]'") from e
        self.anthropic = anthropic
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.name = f"anthropic:{model}"
        self._client = None

    def _get_client(self):
        if self._client is None:
            self._client = self.anthropic.Anthropic(max_retries=2)
        return self._client

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        a = self.anthropic
        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": messages,
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if self.effort and not self.model.startswith(_NO_EFFORT):
            kwargs["output_config"] = {"effort": self.effort}
        try:
            with self._get_client().beta.messages.stream(**kwargs) as stream:
                for text in stream.text_stream:
                    yield text
                final = stream.get_final_message()
            if final.stop_reason == "refusal":
                yield "\nI'm afraid I can't help with that one."
        except a.AuthenticationError as e:
            raise ProviderError("Claude rejected the credentials. Run `ant auth login` again, or check ANTHROPIC_API_KEY.") from e
        except a.PermissionDeniedError as e:
            raise ProviderError(f"This account can't use {self.model}.") from e
        except a.NotFoundError as e:
            raise ProviderError(f"Claude doesn't know the model {self.model!r}. Try --model anthropic:claude-opus-5-5.") from e
        except a.RateLimitError as e:
            raise ProviderError("Claude is rate limiting this account right now; try again in a moment.") from e
        except a.BadRequestError as e:
            msg = getattr(e, "message", "") or str(e)
            if "credit balance" in msg.lower():
                raise ProviderError("The Claude account is out of credits (Console > Billing).") from e
            raise ProviderError(f"Claude refused the request: {msg[:200]}") from e
        except a.APIStatusError as e:
            raise ProviderError(f"Claude returned HTTP {e.status_code}; try again.") from e
        except a.APIConnectionError as e:
            raise ProviderError("Can't reach Claude: check the internet connection.") from e
        except TypeError as e:
            if "authentication" in str(e).lower():
                raise ProviderError(NO_CREDENTIALS) from e
            raise

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        raise ProviderError("Screen control runs on ChatGPT here: use --model chatgpt or --model openai.")
