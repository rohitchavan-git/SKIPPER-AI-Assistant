"""His two brains, found, installed and signed in from SKIPPER (plan Q8).

ChatGPT works through OpenAI's Codex CLI and Claude through Anthropic's Claude Code. For each one SKIPPER shows
whether it's installed (and which version), whether it's signed in, and a button for the next step:

- Install: the vendor's own install command, run in Terminal where you can watch it.
- Sign in, ChatGPT: `codex login --device-auth`. Codex prints a web address and a one-time code; SKIPPER shows
  both in his panel and opens the page, and you approve it there with your ChatGPT account.
- Sign in, Claude: Anthropic's own `claude auth login`, in Terminal (Anthropic's terms keep the Claude sign-in
  with Claude Code itself).

SKIPPER never reads, copies or keeps a sign-in token: each tool keeps its own, and SKIPPER only asks it
"are you signed in?".
"""

from __future__ import annotations

import re
import shlex
import subprocess
import threading
from dataclasses import dataclass
from typing import Callable

INSTALL = {
    "chatgpt": "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
    "claude-code": "curl -fsSL https://claude.ai/install.sh | bash",
}
NAMES = {"chatgpt": "ChatGPT (Codex)", "claude-code": "Claude (Claude Code)"}
_URL = re.compile(r"https://[^\s\"'<>]+")
_CODE = re.compile(r"\b([A-Z0-9]{4,5}-[A-Z0-9]{4,5})\b")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


@dataclass
class Brain:
    key: str  # "chatgpt" | "claude-code": the value Settings > Brain saves
    name: str
    path: str = ""  # where it's installed, "" when it isn't
    version: str = ""
    signed_in: bool | None = None  # None: it can't say (an old Claude Code)

    @property
    def next_step(self) -> str:
        """What the button offers: "install", "sign in" or "" (ready)."""
        if not self.path:
            return "install"
        return "" if self.signed_in is not False else "sign in"

    @property
    def status(self) -> str:
        if not self.path:
            return "Not installed"
        where = f"version {self.version}" if self.version else "installed"
        if self.signed_in is None:
            return f"Installed ({where}); it can't say whether it's signed in"
        return f"Signed in ({where})" if self.signed_in else f"Installed ({where}), not signed in"


def check(find_codex=None, codex_signed_in=None, find_claude=None, claude_signed_in=None, version_of=None,
          run=subprocess.run) -> list[Brain]:
    """Both brains as they are now. Asks each tool; reads no files of theirs."""
    from ..providers import chatgpt, claude_code

    find_codex = find_codex or chatgpt.find_codex
    codex_signed_in = codex_signed_in or chatgpt.codex_signed_in
    find_claude = find_claude or claude_code.find_claude
    claude_signed_in = claude_signed_in or claude_code.signed_in
    version_of = version_of or claude_code.version_of
    codex = Brain("chatgpt", NAMES["chatgpt"])
    exe = find_codex()
    if exe:
        codex.path, codex.signed_in = exe, bool(codex_signed_in(exe))
        try:
            out = run([exe, "--version"], capture_output=True, text=True, timeout=15).stdout or ""
        except (OSError, subprocess.SubprocessError):
            out = ""
        m = re.search(r"(\d+\.\d+\.\d+)", out)
        codex.version = m.group(1) if m else ""
    claude = Brain("claude-code", NAMES["claude-code"])
    exe = find_claude()
    if exe:
        claude.path, claude.signed_in = exe, claude_signed_in(exe)
        claude.version = ".".join(map(str, version_of(exe)))
    return [codex, claude]


def device_code(text: str) -> tuple[str, str]:
    """(web address, one-time code) from what `codex login --device-auth` prints; "" for what isn't there yet."""
    clean = _ANSI.sub("", text or "")
    url = _URL.search(clean)
    code = _CODE.search(clean)
    return (url.group(0).rstrip(".,)") if url else "", code.group(1) if code else "")


class CodexSignIn:
    """`codex login --device-auth` in the background: `on_code(url, code)` once Codex shows them, `on_end(ok)`
    when it finishes. Only Codex sees your sign-in; SKIPPER reads the address and the code it prints for you."""

    def __init__(self, exe: str, on_code: Callable[[str, str], None], on_end: Callable[[bool], None],
                 popen=subprocess.Popen, timeout_s: float = 900) -> None:
        self.exe, self.on_code, self.on_end, self.popen, self.timeout_s = exe, on_code, on_end, popen, timeout_s
        self.proc = None

    def start(self) -> None:
        threading.Thread(target=self._run, name="skipper-codex-login", daemon=True).start()

    def _run(self) -> None:
        from ..providers.chatgpt import _child_env

        try:
            self.proc = self.popen([self.exe, "login", "--device-auth"], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True, env=_child_env())
        except OSError:
            self.on_end(False)
            return
        seen, shown = "", False
        timer = threading.Timer(self.timeout_s, self.cancel)
        timer.start()
        try:
            for line in self.proc.stdout or []:
                seen += line
                url, code = device_code(seen)
                if url and code and not shown:
                    shown = True
                    self.on_code(url, code)
            ok = self.proc.wait() == 0
        finally:
            timer.cancel()
        self.on_end(ok)

    def cancel(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()


def in_terminal(command: str, run=subprocess.run) -> bool:
    """Run a command in a new Terminal window, where you watch it (and type, if it asks)."""
    script = f'tell application "Terminal"\nactivate\ndo script {_applescript_string(command)}\nend tell'
    try:
        return run(["osascript", "-e", script], capture_output=True, text=True, timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def claude_sign_in_command(exe: str) -> str:
    return f"{shlex.quote(exe)} auth login"


def _applescript_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
