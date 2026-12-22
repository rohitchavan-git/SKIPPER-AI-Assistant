"""ChatGPT through your ChatGPT plan, by way of OpenAI's official Codex CLI.

Sign in once with `codex login` (your ChatGPT account, in the browser). FRIDAY
then runs `codex exec` for each request, so usage counts against your
ChatGPT plan's limits instead of an API bill. No API key is read or needed:
OPENAI_API_KEY and CODEX_API_KEY are removed from the child process so the
plan sign-in is always the one used.

Each call runs in a private empty folder (~/.friday/codex-work), read-only,
without saving a session. Screen steps attach the screenshot with --image
and pin the answer to a JSON schema with --output-schema.

Slower than the API (a few seconds a request), since every call starts the CLI.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Iterator

from .base import ProviderError, parse_json_object

NOT_INSTALLED = (
    "The Codex CLI isn't installed, and FRIDAY needs it to use your ChatGPT plan. "
    "Install it: curl -fsSL https://chatgpt.com/codex/install.sh | sh   then sign in: codex login. "
    "Or use an OpenAI API key: --model openai"
)
NOT_SIGNED_IN = "ChatGPT isn't signed in for the Codex CLI. Run: codex login"
_REPLY_RULES = (
    "Reply now with only what you would say out loud to the user, following the instructions above. "
    "Do not run commands, read files or use tools: just answer."
)


def find_codex() -> str | None:
    return shutil.which(os.environ.get("FRIDAY_CODEX", "codex"))


def codex_signed_in(exe: str | None = None) -> bool:
    exe = exe or find_codex()
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "login", "status"], capture_output=True, text=True, timeout=15, env=_child_env())
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


def _child_env() -> dict:
    env = dict(os.environ)
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY"):
        env.pop(key, None)
    return env


def render_conversation(system: str, messages: list[dict]) -> str:
    lines = ["# Instructions", system.strip(), "", "# Conversation so far"]
    for m in messages:
        who = "User" if m["role"] == "user" else "You"
        content = m["content"] if isinstance(m["content"], str) else str(m["content"])
        lines.append(f"{who}: {content.strip()}")
    lines += ["", _REPLY_RULES]
    return "\n".join(lines)


class ChatGPTProvider:
    def __init__(self, model: str = "", home: Path | None = None, extra_args: str = "",
                 timeout: float = 180.0) -> None:
        self.exe = find_codex()
        if not self.exe:
            raise ProviderError(NOT_INSTALLED)
        self.model = model
        self.name = f"chatgpt:{model}" if model else "chatgpt"
        self.workdir = Path(home or Path.home() / ".friday") / "codex-work"
        self.extra = shlex.split(extra_args) if extra_args else []
        self.timeout = timeout

    def _argv(self, *more: str) -> list[str]:
        argv = [self.exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "read-only", "-C", str(self.workdir)]
        if self.model:
            argv += ["-m", self.model]
        return argv + self.extra + list(more)

    def _events(self, argv: list[str], prompt: str) -> Iterator[dict]:
        """Run codex exec with the prompt on stdin; yield its JSON events as they arrive."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", errors="replace", env=_child_env(),
                                    cwd=self.workdir)  # never the folder you ran friday from
        except OSError as e:
            raise ProviderError(f"Couldn't start the Codex CLI: {e}") from e
        err: list[str] = []
        reader = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)  # type: ignore[union-attr]
        reader.start()
        timed_out = threading.Event()

        def kill() -> None:
            timed_out.set()
            proc.kill()

        timer = threading.Timer(self.timeout, kill)
        timer.start()
        failure = ""
        try:
            assert proc.stdin and proc.stdout
            proc.stdin.write(prompt)
            proc.stdin.close()
            for line in proc.stdout:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                kind = event.get("type", "")
                if kind in {"error", "turn.failed"}:
                    failure = _event_message(event) or failure
                    continue
                yield event
            proc.wait()
        except BaseException:
            proc.kill()
            raise
        finally:
            timer.cancel()
            reader.join(timeout=2)
        if timed_out.is_set():
            raise ProviderError("ChatGPT took too long to answer.")
        if proc.returncode != 0 or failure:
            raise ProviderError(_explain(failure, "".join(err)))

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        first = True
        for event in self._events(self._argv(), render_conversation(system, messages)):
            text = _agent_text(event)
            if text:
                yield ("" if first else "\n") + text
                first = False

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        suffix = ".png" if mime == "image/png" else ".jpg"
        with tempfile.TemporaryDirectory(prefix="friday-") as tmp:
            shot = Path(tmp) / f"screen{suffix}"
            shot.write_bytes(image)
            schema_file = Path(tmp) / "step.schema.json"
            schema_file.write_text(json.dumps(schema), encoding="utf-8")
            last = Path(tmp) / "last.txt"
            argv = self._argv("--output-schema", str(schema_file), "-o", str(last), f"--image={shot}")
            texts = [t for t in (_agent_text(e) for e in self._events(argv, f"{system}\n\n{prompt}")) if t]
            answer = last.read_text(encoding="utf-8") if last.exists() and last.stat().st_size else ""
        return parse_json_object(answer or (texts[-1] if texts else ""), "ChatGPT")


def _agent_text(event: dict) -> str:
    if event.get("type") != "item.completed":
        return ""
    item = event.get("item") or {}
    if (item.get("type") or item.get("item_type")) in {"agent_message", "assistant_message"}:
        return str(item.get("text") or "").strip()
    return ""


def _event_message(event: dict) -> str:
    for key in ("message", "error"):
        value = event.get(key)
        if isinstance(value, dict):
            value = value.get("message")
        if value:
            return str(value)
    return ""


def _explain(failure: str, stderr: str) -> str:
    text = f"{failure}\n{stderr}".strip()
    low = text.lower()
    if "login" in low or "not logged in" in low or "unauthorized" in low or "401" in low:
        return NOT_SIGNED_IN
    if "usage limit" in low or "rate limit" in low or "429" in low:
        return "Your ChatGPT plan's usage limit is reached for now. Try later, or use an API key with --model openai."
    tail = " ".join(text.split())[-200:]
    return f"The Codex CLI failed: {tail or 'no details'}"
