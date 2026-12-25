"""The basics, without the model (#5): brightness, Do Not Disturb, screenshots and finding files.

Each one is a few milliseconds of macOS: no model, no network. What macOS gives no way to do directly
(Do Not Disturb has no command) goes through a shortcut of yours if there is one, and otherwise to the
screen, where he does it in Control Center as you would.

    brightness 0-100 | up | down      the built-in display, through DisplayServices (no permission)
    focus on | off                    your shortcut named like "Do Not Disturb On", else on screen
    screenshot screen | window | selection    to where your screenshots go (Desktop unless changed)
    findfile <name>                   Spotlight, in your home folder; the best match shown in Finder
"""

from __future__ import annotations

import ctypes
import ctypes.util
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

Run = Callable[[list[str]], subprocess.CompletedProcess]


def _run(argv: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


# ---- brightness -----------------------------------------------------------------------------------

class Brightness:
    """The main display's brightness, 0.0 to 1.0, through Apple's DisplayServices (built-in displays;
    an external monitor usually has its own buttons)."""

    def __init__(self) -> None:
        self._ds = self._cg = None
        try:
            self._ds = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
            self._cg = ctypes.CDLL(ctypes.util.find_library("CoreGraphics") or "CoreGraphics")
            self._cg.CGMainDisplayID.restype = ctypes.c_uint32
            self._ds.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
            self._ds.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
        except (OSError, AttributeError):
            self._ds = None

    def get(self) -> float | None:
        if self._ds is None:
            return None
        value = ctypes.c_float()
        if self._ds.DisplayServicesGetBrightness(self._cg.CGMainDisplayID(), ctypes.byref(value)) != 0:
            return None
        return max(0.0, min(1.0, value.value))

    def set(self, level: float) -> bool:
        if self._ds is None:
            return False
        return self._ds.DisplayServicesSetBrightness(self._cg.CGMainDisplayID(), max(0.0, min(1.0, level))) == 0


def brightness_target(arg: str, now: float | None) -> float | None:
    """Where "up", "down" or "70" takes the brightness from `now` (steps of a tenth)."""
    if arg in {"up", "down"}:
        if now is None:
            return None
        return max(0.0, min(1.0, round(now + (0.1 if arg == "up" else -0.1), 2)))
    return int(arg) / 100


# ---- Do Not Disturb ---------------------------------------------------------------------------------

_FOCUS_NAMES = {
    "on": ("skipper focus on", "skipper do not disturb on", "do not disturb on", "turn on do not disturb",
           "dnd on", "focus on", "turn on focus"),
    "off": ("skipper focus off", "skipper do not disturb off", "do not disturb off", "turn off do not disturb",
            "dnd off", "focus off", "turn off focus"),
}


def focus_shortcut(state: str, run: Run = _run) -> str | None:
    """Your shortcut that turns Do Not Disturb on or off (by its name), or None."""
    try:
        names = run(["shortcuts", "list"]).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return None
    by_name = {" ".join(n.lower().split()): n for n in names if n.strip()}
    return next((by_name[w] for w in _FOCUS_NAMES[state] if w in by_name), None)


FOCUS_ON_SCREEN = {"on": "Turn on Do Not Disturb: open Control Center from the menu bar, click Focus, then Do Not "
                         "Disturb.",
                   "off": "Turn off Do Not Disturb: open Control Center from the menu bar and click the Focus that's "
                          "on to turn it off."}


# ---- screenshots ------------------------------------------------------------------------------------

# ---- switches: dark mode and Wi-Fi (#4) ----------------------------------------------------------------------

_DARK_GET = 'tell application "System Events" to tell appearance preferences to get dark mode'
_DARK_SET = 'tell application "System Events" to tell appearance preferences to set dark mode to {}'


def wifi_device(run) -> str:
    """The Wi-Fi interface (en0 on most Macs), from networksetup."""
    try:
        out = run(["networksetup", "-listallhardwareports"]).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"Hardware Port: (?:Wi-Fi|AirPort)\s*\nDevice: (\S+)", out or "")
    return m.group(1) if m else ""


def get_switch(thing: str, run) -> bool | None:
    """Is dark mode / Wi-Fi on now? None when he can't tell."""
    try:
        if thing == "dark":
            out = run(["defaults", "read", "-g", "AppleInterfaceStyle"]).stdout or ""
            return out.strip().lower() == "dark"
        if thing == "wifi":
            dev = wifi_device(run)
            out = run(["networksetup", "-getairportpower", dev]).stdout if dev else ""
            return None if not out else out.strip().lower().endswith(": on")
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def set_switch(thing: str, on: bool, run) -> bool:
    """Turn dark mode (one line of AppleScript; macOS asks once to let SKIPPER control System Events) or Wi-Fi
    (networksetup) on or off."""
    try:
        if thing == "dark":
            return run(["osascript", "-e", _DARK_SET.format("true" if on else "false")], timeout=10).returncode == 0
        if thing == "wifi":
            dev = wifi_device(run)
            return bool(dev) and run(["networksetup", "-setairportpower", dev, "on" if on else "off"],
                                     timeout=15).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def screenshot_folder(run: Run = _run, home: Path | None = None) -> Path:
    """Where your screenshots go: the folder set in the Screenshot app, else the Desktop."""
    home = home or Path.home()
    try:
        r = run(["defaults", "read", "com.apple.screencapture", "location"])
        if r.returncode == 0 and r.stdout.strip():
            folder = Path(r.stdout.strip()).expanduser()
            if folder.is_dir():
                return folder
    except (OSError, subprocess.SubprocessError):
        pass
    return home / "Desktop"


def screenshot_name(now: float | None = None) -> str:
    """The name macOS gives a screenshot: "Screenshot 2026-12-25 at 10.30.12.png"."""
    t = time.localtime(time.time() if now is None else now)
    return time.strftime("Screenshot %Y-%m-%d at %H.%M.%S.png", t)


def front_window_id() -> int | None:
    """The front app's frontmost window, for a screenshot of just that window."""
    try:
        import Quartz
        from AppKit import NSWorkspace

        pid = NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID)
        for w in windows or []:
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0:
                return int(w["kCGWindowNumber"])
    except Exception:
        return None
    return None


def screenshot_argv(kind: str, path: Path, window: int | None) -> list[str]:
    if kind == "window":
        return ["screencapture", "-x", "-o", f"-l{window}", str(path)] if window else \
            ["screencapture", "-x", "-o", "-iW", str(path)]
    if kind == "selection":
        return ["screencapture", "-x", "-i", str(path)]
    return ["screencapture", "-x", str(path)]


# ---- finding files ----------------------------------------------------------------------------------

_SKIP = re.compile(r"/(?:Library|\.Trash|node_modules|\.git|\.venv|site-packages|__pycache__)/|/\.[^/]+/|"
                   r"\.app/|\.photoslibrary/|\.musiclibrary/")


@dataclass
class Found:
    path: Path
    score: float

    @property
    def folder(self) -> str:
        parent = self.path.parent
        try:
            return str(parent.relative_to(Path.home())) or "your home folder"
        except ValueError:
            return str(parent)


def find_files(query: str, run: Run = _run, home: Path | None = None, limit: int = 5) -> list[Found]:
    """Files and folders in your home folder whose name has these words, best first: the whole name, then
    names that start with it, then the most recently changed."""
    home = home or Path.home()
    words = [w for w in re.split(r"\s+", query.strip()) if w]
    if not words:
        return []
    try:
        out = run(["mdfind", "-onlyin", str(home), "-name", max(words, key=len)]).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for line in out.splitlines():
        p = Path(line)
        if not line or _SKIP.search(line + "/"):
            continue
        name = p.name.lower()
        stem = p.stem.lower() if p.is_file() else name
        if not all(w.lower() in name for w in words):
            continue
        q = " ".join(words).lower()
        score = 3.0 if stem == q else 2.0 if stem.startswith(q) else 1.0
        try:
            score += min(p.stat().st_mtime / 1e10, 0.99)  # newer first, within the same kind of match
        except OSError:
            continue
        found.append(Found(p, score))
    found.sort(key=lambda f: -f.score)
    return found[:limit]
