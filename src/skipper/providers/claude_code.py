"""Claude through your Claude plan, by way of Anthropic's Claude Code command line.

Sign in once with `claude auth login` (your Claude account, in the browser). SKIPPER then
runs `claude -p` for each request, so usage counts against your Claude plan instead of an
API bill. As with ChatGPT through Codex, no API key is read: ANTHROPIC_API_KEY and the like
are removed from the child process, along with the variables a Claude Code session sets for
the programs it starts, so the sign-in on this Mac is always the one used.

Claude Code is used only as a brain here: every call runs with no tools at all (`--tools ""`),
no MCP servers, no settings, hooks or skills, no saved session, in a private empty folder
(~/.skipper/claude-work). It can't run commands or read files; SKIPPER's own hands do the
clicking and typing, with SKIPPER's safety rules. Screen steps send the screenshot inline and
ask for the step's JSON with --json-schema.

When several copies of Claude Code are installed (npm, Homebrew, the native installer), the
newest is used. SKIPPER_CLAUDE picks one by path.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Iterator

from .base import ProviderError, parse_json_object
from .chatgpt import render_conversation
from ..config import setting

NOT_INSTALLED = (
    "Claude Code isn't installed, and SKIPPER needs it to use your Claude plan. "
    "Install it: curl -fsSL https://claude.ai/install.sh | bash   then sign in: claude auth login. "
    "Or use an Anthropic API key: --model anthropic"
)
NOT_SIGNED_IN = "Claude Code isn't signed in. Run: claude auth login   (with your Claude account), then try again."
DEFAULT_MODEL = "claude-opus-5-5"
_NO_MCP = '{"mcpServers":{}}'
_PLACES = ("/opt/homebrew/bin/claude", "/usr/local/bin/claude", "~/.local/bin/claude", "~/.claude/local/claude",
           "~/.npm-global/bin/claude")


def version_of(exe: str) -> tuple[int, ...]:
    """(2, 1, 328) from `claude --version` ("2.1.328 (Claude Code)"); () if it doesn't answer."""
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=15, env=child_env())
    except (OSError, subprocess.SubprocessError):
        return ()
    m = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", r.stdout or "")
    return tuple(int(g) for g in m.groups()) if m else ()


def candidates() -> list[str]:
    """Every `claude` on PATH and in the usual places, each once."""
    seen: list[str] = []
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        if folder:
            seen.append(os.path.join(folder, "claude"))
    seen += [os.path.expanduser(p) for p in _PLACES]
    out: list[str] = []
    for p in seen:
        if os.path.isfile(p) and os.access(p, os.X_OK):
            real = os.path.realpath(p)
            if real not in {os.path.realpath(q) for q in out}:
                out.append(p)
    return out


def find_claude(version=version_of) -> str | None:
    """SKIPPER_CLAUDE if set, else the newest Claude Code installed."""
    chosen = setting("CLAUDE")
    if chosen:
        return shutil.which(chosen)
    found = [(version(p), p) for p in candidates()]
    found = [(v, p) for v, p in found if v]
    return max(found)[1] if found else None


def child_env() -> dict:
    """This environment without API keys and without what a Claude Code session sets for its children
    (which would make the inner Claude skip your sign-in or talk to that session instead)."""
    return {key: value for key, value in os.environ.items()
            if not key.startswith(("ANTHROPIC_", "CLAUDE")) or key == "CLAUDE_CONFIG_DIR"}  # where your sign-in is


def signed_in(exe: str | None = None) -> bool | None:
    """True or False from `claude auth status`; None when this Claude Code is too old to say."""
    exe = exe or find_claude()
    if not exe:
        return False
    try:
        r = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=20, env=child_env())
        status = json.loads(r.stdout[r.stdout.find("{"):]) if "{" in r.stdout else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    if not isinstance(status, dict) or "loggedIn" not in status:
        return None
    return bool(status["loggedIn"])


class ClaudeCodeProvider:
    def __init__(self, model: str = "", home: Path | None = None, effort: str = "", timeout: float = 180.0,
                 exe: str | None = None) -> None:
        self.exe = exe or find_claude()
        if not self.exe:
            raise ProviderError(NOT_INSTALLED)
        self.model = model or DEFAULT_MODEL
        self.name = f"claude-code:{self.model}"
        self.effort = effort
        self.workdir = Path(home or Path.home() / ".skipper") / "claude-work"
        self.timeout = timeout

    def _argv(self, system: str, *more: str) -> list[str]:
        argv = [self.exe, "-p", "--output-format", "stream-json", "--verbose", "--system-prompt", system,
                "--tools", "", "--strict-mcp-config", "--mcp-config", _NO_MCP, "--setting-sources", "",
                "--disable-slash-commands", "--no-session-persistence", "--model", self.model]
        if self.effort:
            argv += ["--effort", self.effort]
        return argv + list(more)

    def _events(self, argv: list[str], stdin: str) -> Iterator[dict]:
        """Run claude -p with `stdin`; yield its JSON events as they arrive."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", errors="replace", env=child_env(),
                                    cwd=self.workdir)  # never the folder you ran skipper from
        except OSError as e:
            raise ProviderError(f"Couldn't start Claude Code: {e}") from e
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
            proc.stdin.write(stdin)
            proc.stdin.close()
            for line in proc.stdout:
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "result" and (event.get("is_error") or
                                                      str(event.get("subtype", "")).startswith("error")):
                    failure = str(event.get("result") or event.get("subtype") or "failed")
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
            raise ProviderError("Claude took too long to answer.")
        if failure or proc.returncode != 0:
            raise ProviderError(explain(failure, "".join(err)))

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        """His reply as it is written (Claude Code's partial messages)."""
        prompt = render_conversation(system, messages)
        streamed = False
        whole = ""
        for event in self._events(self._argv(system, "--include-partial-messages"), prompt):
            delta = _text_delta(event)
            if delta:
                streamed = True
                yield delta
            elif event.get("type") == "assistant":
                whole += _assistant_text(event)
        if not streamed and whole:  # a Claude Code that doesn't send partial messages
            yield whole

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        message = {"type": "user", "message": {"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": mime,
                                         "data": base64.b64encode(image).decode()}},
            {"type": "text", "text": prompt},
        ]}}
        argv = self._argv(system, "--input-format", "stream-json", "--json-schema", json.dumps(schema))
        texts: list[str] = []
        for event in self._events(argv, json.dumps(message) + "\n"):
            if event.get("type") == "result":
                structured = event.get("structured_output")
                if isinstance(structured, dict):
                    return structured
                texts.append(str(event.get("result") or ""))
            elif event.get("type") == "assistant":
                texts.append(_assistant_text(event))
        answer = next((t for t in reversed(texts) if t.strip()), "")
        return parse_json_object(answer, "Claude")


def _text_delta(event: dict) -> str:
    if event.get("type") != "stream_event":
        return ""
    inner = event.get("event") or {}
    delta = inner.get("delta") or {}
    if inner.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
        return str(delta.get("text") or "")
    return ""


def _assistant_text(event: dict) -> str:
    content = (event.get("message") or {}).get("content") or []
    return "".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def explain(failure: str, stderr: str) -> str:
    text = f"{failure}\n{stderr}".strip()
    low = text.lower()
    if any(w in low for w in ("/login", "not logged in", "invalid api key", "oauth", "unauthorized", "401",
                              "authentication")):
        return NOT_SIGNED_IN
    if "usage limit" in low or "rate limit" in low or "rate_limit" in low or "429" in low or "limit reached" in low:
        return "Your Claude plan's usage limit is reached for now. Try later, or switch the brain to ChatGPT."
    if "model" in low and ("not found" in low or "not available" in low or "invalid" in low or "404" in low):
        return ("Your Claude plan doesn't offer that model through Claude Code. "
                "Pick another: SKIPPER_MODEL=claude-code:sonnet")
    tail = " ".join(text.split())[-200:]
    return f"Claude Code failed: {tail or 'no details'}"
