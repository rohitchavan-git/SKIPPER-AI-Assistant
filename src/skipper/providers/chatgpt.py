"""ChatGPT through your ChatGPT plan, by way of OpenAI's official Codex CLI.

Sign in once with `codex login` (your ChatGPT account, in the browser). SKIPPER
then runs `codex exec` for each request, so usage counts against your
ChatGPT plan's limits instead of an API bill. No API key is read or needed:
OPENAI_API_KEY and CODEX_API_KEY are removed from the child process so the
plan sign-in is always the one used.

Each call runs in a private empty folder (~/.skipper/codex-work), read-only,
without saving a session. Screen steps attach the screenshot with --image
and pin the answer to a JSON schema with --output-schema.

ChatGPT is only his brain: it answers, and SKIPPER does the looking and clicking
with his own safety checks. So Codex runs locked down (`lockdown_args`): without
your own Codex config and rules (so none of your MCP servers or plugins load),
and with every tool that could reach your Mac switched off: the shell, browser
and computer use, plugins, hooks, viewing image files. Sign-in is unaffected.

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
from ..config import setting

NOT_INSTALLED = (
    "The Codex CLI isn't installed, and SKIPPER needs it to use your ChatGPT plan. "
    "Install it: curl -fsSL https://chatgpt.com/codex/install.sh | sh   then sign in: codex login. "
    "Or use an OpenAI API key: --model openai"
)
NOT_SIGNED_IN = "ChatGPT isn't signed in for the Codex CLI. Run: codex login"
_REPLY_RULES = (
    "Reply now with only what you would say to the user, following the instructions above. "
    "Do not run commands, read files or use tools: just answer."
)


# Codex features that let it act on its own: the shell, the browser, the computer, plugins and add-ons,
# reading image files from disk. Off, so ChatGPT can only answer. (`codex features list` names them.)
# With code_mode_host off, Codex warns that Code Mode "will fail closed": a warning item, not a failure.
LOCKED_OFF = (
    "shell_tool", "unified_exec", "unified_exec_tty", "shell_snapshot", "apps", "plugins", "remote_plugin",
    "hooks", "browser_use", "browser_use_external", "browser_use_full_cdp_access", "in_app_browser",
    "computer_use", "in_app_local_automation", "image_generation", "view_image", "code_mode_host",
    "skill_mcp_dependency_install", "workspace_dependencies", "tool_suggest", "sleep_tool", "goals",
    "external_agent_memory_import", "multi_agent",
)
_LOCKDOWN: dict[str, list[str]] = {}


def lockdown_args(exe: str, run=subprocess.run) -> list[str]:
    """The flags that keep Codex to answering, as far as this Codex supports them (older ones lack some):
    don't load your config.toml or rules, no subagents, and LOCKED_OFF switched off. Asked once per Codex."""
    if exe in _LOCKDOWN:
        return _LOCKDOWN[exe]
    try:
        flags = run([exe, "exec", "--help"], capture_output=True, text=True, timeout=20,
                    stdin=subprocess.DEVNULL).stdout
        listed = run([exe, "features", "list"], capture_output=True, text=True, timeout=20,
                     stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        flags = listed = ""
    args = [f for f in ("--ignore-user-config", "--ignore-rules", "--no-subagents") if f in flags]
    known = {cols[0] for cols in (line.split() for line in listed.splitlines())
             if len(cols) >= 3 and cols[1] != "removed"}
    if "--disable" in flags:
        for feature in LOCKED_OFF:
            if feature in known:
                args += ["--disable", feature]
    _LOCKDOWN[exe] = args
    return args


def locked_down(args: list[str]) -> bool:
    """Whether Codex can't use your config or its shell: what `skipper doctor` checks."""
    return "--ignore-user-config" in args and "shell_tool" in args


def find_codex() -> str | None:
    return shutil.which(setting("CODEX", "codex"))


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
        self.workdir = Path(home or Path.home() / ".skipper") / "codex-work"
        self.extra = shlex.split(extra_args) if extra_args else []
        self.timeout = timeout
        self.lockdown = lockdown_args(self.exe)

    def _argv(self, *more: str) -> list[str]:
        argv = [self.exe, "exec", "--json", "--ephemeral", "--skip-git-repo-check",
                "--sandbox", "read-only", "-C", str(self.workdir)] + self.lockdown
        if self.model:
            argv += ["-m", self.model]
        return argv + self.extra + list(more)

    def _events(self, argv: list[str], prompt: str) -> Iterator[dict]:
        """Run codex exec with the prompt on stdin; yield its JSON events as they arrive."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf-8", errors="replace", env=_child_env(),
                                    cwd=self.workdir)  # never the folder you ran skipper from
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
        with tempfile.TemporaryDirectory(prefix="skipper-") as tmp:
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
