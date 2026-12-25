"""Check for Updates (plan Q10): upgrade SKIPPER with uv, keep the launcher, reopen him, and say what changed.

`uv tool upgrade skipper-ai-assistant` fetches the newest SKIPPER from GitHub (it remembers how you installed
him, --overrides included). Then `skipper install-app` refreshes SKIPPER.app without touching its launcher, so
macOS keeps your permissions (Q2), and he reopens. What changed comes from the CHANGES.md he ships with.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

PACKAGE = "skipper-ai-assistant"
_VERSION = re.compile(r"(\d+)\.(\d+)\.(\d+)")


@dataclass
class Update:
    before: str
    after: str
    ok: bool
    detail: str = ""  # uv's last line when it failed

    @property
    def changed(self) -> bool:
        return self.ok and _key(self.after) > _key(self.before)


def _key(version: str) -> tuple[int, ...]:
    m = _VERSION.search(version or "")
    return tuple(int(g) for g in m.groups()) if m else ()


def find_uv() -> str:
    for p in (shutil.which("uv"), os.path.expanduser("~/.local/bin/uv"), os.path.expanduser("~/.cargo/bin/uv"),
              "/opt/homebrew/bin/uv", "/usr/local/bin/uv"):
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    return ""


def installed_version(python: str, run=subprocess.run) -> str:
    """The version the uv tool's own Python sees now (a fresh process, so not this one's)."""
    try:
        r = run([python, "-c", f"import importlib.metadata as m; print(m.version('{PACKAGE}'))"],
                capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return ""
    return (r.stdout or "").strip() if r.returncode == 0 else ""


def upgrade(python: str, uv: str = "", run=subprocess.run) -> Update:
    """Upgrade with uv and report the versions before and after."""
    before = installed_version(python, run)
    uv = uv or find_uv()
    if not uv:
        return Update(before, before, False, "uv isn't installed")
    try:
        r = run([uv, "tool", "upgrade", PACKAGE], capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.SubprocessError) as e:
        return Update(before, before, False, str(e))
    if r.returncode != 0:
        last = [line for line in (r.stderr or r.stdout or "").splitlines() if line.strip()]
        return Update(before, before, False, last[-1] if last else f"uv exited with {r.returncode}")
    return Update(before, installed_version(python, run) or before, True)


def whats_new(changes: str, before: str, after: str, limit: int = 6) -> list[str]:
    """The bullet points of every version after `before` up to `after`, from CHANGES.md ("## 0.16.0" headings)."""
    out, take = [], False
    for line in (changes or "").splitlines():
        m = re.match(r"^##\s+v?(\d+\.\d+\.\d+)", line)
        if m:
            take = _key(before) < _key(m.group(1)) <= _key(after)
            continue
        if take and line.lstrip().startswith(("- ", "* ")):
            out.append(line.strip()[2:].strip())
    if len(out) > limit:  # the alert stays short: the rest are a line away
        return out[:limit - 1] + [f"\u2026and {len(out) - limit + 1} more (see the README)"]
    return out


def changes_file() -> Path:
    return Path(__file__).resolve().parent.parent / "CHANGES.md"


def reopen_later(app: Path, run=subprocess.Popen) -> None:
    """Open SKIPPER.app again a moment after this one quits."""
    run(["/bin/sh", "-c", f'sleep 1.5; open "{app}"'], start_new_session=True, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL)


def check_for_updates(ui, log, in_app: bool, reinstall, quit_now, app: Path) -> None:  # pragma: no cover - draws
    """Menu bar icon > Check for Updates…: upgrade in the background, then say what changed and offer a restart.
    SKIPPER.app's launcher stays as it is (install_app keeps an identical one), so macOS keeps your permissions."""
    import sys
    import threading

    from AppKit import NSAlert

    from .ui import on_main

    ui.note("Checking for a newer SKIPPER…")

    def tell(title: str, text: str, restart: bool = False) -> None:
        alert = NSAlert.alloc().init()
        alert.setMessageText_(title)
        alert.setInformativeText_(text)
        if restart:
            alert.addButtonWithTitle_("Restart SKIPPER")
            alert.addButtonWithTitle_("Later")
        if alert.runModal() == 1000 and restart:
            try:
                reinstall()  # new code in SKIPPER.app; the launcher, and your permissions, stay
            except Exception as e:  # the app is still the old one: say so, don't restart into it
                log(f"update: install-app failed: {e}")
                tell("Updated, but SKIPPER.app wasn't refreshed", f"{e}. Run: skipper install-app")
                return
            reopen_later(app)
            quit_now()

    def run() -> None:
        result = upgrade(sys.executable)
        log(f"update: {result.before} -> {result.after} ok={result.ok} {result.detail}")
        if not result.ok:
            on_main(lambda: tell("Couldn't check for updates", result.detail))
            return
        if not result.changed:
            on_main(lambda: tell("You have the newest SKIPPER", f"Version {result.before}."))
            return
        try:
            new = whats_new(changes_file().read_text(encoding="utf-8"), result.before, result.after)
        except OSError:
            new = []
        text = "What's new:\n" + "\n".join(f"• {line}" for line in new) if new else "See the README for what's new."
        if in_app:
            on_main(lambda: tell(f"Updated to {result.after}", text + "\n\nRestart to use it.", restart=True))
        else:
            on_main(lambda: tell(f"Updated to {result.after}", text + "\n\nQuit and start `skipper app` again."))

    threading.Thread(target=run, name="skipper-update", daemon=True).start()
