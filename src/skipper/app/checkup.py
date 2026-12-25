"""The permissions check-up: why a switch that worked has stopped, and the smallest fix.

macOS can turn a permission off behind SKIPPER's back. It asks again about Screen Recording every so
often; macOS 27.3 can ask again after a restart; and a SKIPPER.app whose launcher changed counts as a new
app, so its old switch can still look on in System Settings without working. So the check-up remembers,
for each permission, which launcher it last worked for (permissions.json in SKIPPER's folder), and at
start, after an update and while Permissions… is open, it compares.

It only remembers what SKIPPER.app itself was allowed: started from a terminal, the permissions macOS
reports are the terminal's.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .permissions import Permission, can_reset, permissions_for

STATE_FILE = "permissions.json"


@dataclass(frozen=True)
class Finding:
    text: str
    key: str = ""  # the permission it's about
    fix: str = ""  # "reset": forget SKIPPER's entry, then turn it on again; "turn on": open its page; "open app"


def launcher_id(app: Path) -> str:
    """Which SKIPPER.app this is, as macOS sees it: its launcher's bytes. "" if there's none."""
    try:
        return hashlib.sha256((app / "Contents" / "MacOS" / "SKIPPER").read_bytes()).hexdigest()[:16]
    except OSError:
        return ""


def is_managed(run=subprocess.run) -> bool:  # an organisation's profiles can lock these switches
    try:
        out = run(["/usr/bin/profiles", "status", "-type", "enrollment"], capture_output=True, text=True,
                  timeout=5, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "MDM enrollment: Yes" in out


def _why_off(p: Permission, version: tuple[int, int]) -> str:
    if p.key == "screen":
        return ": macOS asks again about it every so often"
    if p.key == "accessibility" and version >= (27, 3):
        return ": macOS 27.3 can ask again after a restart"
    return ""


class Checkup:
    def __init__(self, home: Path, control: str, *, in_app: bool, launcher: str, version: tuple[int, int],
                 app_version: str, check: Callable[[str], bool] | None = None, managed: bool = False,
                 host: str = "your terminal app", permissions: tuple[Permission, ...] | None = None) -> None:
        self.path = home / STATE_FILE
        self.control, self.in_app, self.launcher = control, in_app, launcher
        self.version, self.app_version = version, app_version
        self.managed, self.host = managed, host
        self.permissions = permissions or permissions_for(version)
        if check is None:
            from .permissions import is_on as check
        self._check = check

    def _state(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def run(self, on: dict[str, bool] | None = None) -> list[Finding]:
        """What has changed, worst first. `on`: what's on now, if already looked up."""
        on = on if on is not None else {p.key: bool(self._check(p.key)) for p in self.permissions}
        state = self._state()
        granted = state.get("granted", {}) if isinstance(state.get("granted"), dict) else {}
        found: list[Finding] = []
        if not self.in_app:
            if self.launcher:
                found.append(Finding(f"SKIPPER is running from {self.host}, so macOS gives his permissions to "
                                     f"{self.host}. Open SKIPPER.app (⌘Space, SKIPPER) and they go to SKIPPER.",
                                     fix="open app"))
        else:
            for p in self.permissions:
                was = granted.get(p.key)
                if on.get(p.key) or not was or not p.needed(self.control):
                    continue
                if was != self.launcher:
                    if can_reset(p.key, self.version):
                        found.append(Finding(
                            f"SKIPPER.app changed since you turned on {p.name}, and macOS counts it as a new app: "
                            "its switch can look on in System Settings without working. Reset it, then turn it "
                            "on again.", p.key, "reset"))
                    else:
                        found.append(Finding(
                            f"SKIPPER.app changed since you turned on {p.name}, and macOS counts it as a new app. "
                            f"In System Settings > {p.name}, remove SKIPPER with −, then add him again.",
                            p.key, "turn on"))
                else:
                    found.append(Finding(f"macOS turned off {p.name} since SKIPPER last used it"
                                         f"{_why_off(p, self.version)}. Turn it on again.", p.key, "turn on"))
        if self.managed:
            found.append(Finding("Your organisation manages this Mac: if a switch is greyed out in System "
                                 "Settings, ask them to allow SKIPPER."))
        old = state.get("version")
        needed_on = all(on.get(p.key) for p in self.permissions if p.needed(self.control) and not p.optional)
        if self.in_app and old and old != self.app_version and not found and needed_on:
            found.append(Finding(f"Updated to {self.app_version}: every permission SKIPPER had still works."))
        return found

    def remember(self, on: dict[str, bool] | None = None) -> None:
        """Note which permissions work now, for this launcher, and this version (SKIPPER.app only)."""
        if not self.in_app:
            return
        on = on if on is not None else {p.key: bool(self._check(p.key)) for p in self.permissions}
        state = self._state()
        granted = state.get("granted", {}) if isinstance(state.get("granted"), dict) else {}
        for key, is_on in on.items():
            if is_on:
                granted[key] = self.launcher
        state.update(granted=granted, version=self.app_version, launcher=self.launcher)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(state, indent=1) + "\n")
        except OSError:
            pass

    def summary(self, found: list[Finding] | None = None) -> str:
        """One or two lines for the Permissions window."""
        found = self.run() if found is None else found
        if not found:
            return "Check-up: nothing has changed since SKIPPER last checked."
        more = f" (and {len(found) - 1} more)" if len(found) > 1 else ""
        return "Check-up: " + found[0].text + more
