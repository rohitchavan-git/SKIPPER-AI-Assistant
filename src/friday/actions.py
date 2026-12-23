"""Commands she can run on the computer, and the gate every command passes.

Each command is one line, `verb argument`, written by the model (after `>> `)
or by the instant grammar. Before anything runs, `check()` validates it: a
known verb, an argument of the right shape and size, web addresses only over
http(s) and without embedded credentials, no shell anywhere. Unknown or
malformed commands are refused and never run. `--dry-run` prints what would
run; `--no-actions` refuses everything.

To add a command: add a verb to VERBS, validate it in `check()`, run it in
`Actions._run_<verb>()`, and list it in persona.COMMANDS.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import threading
import urllib.parse
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .durations import parse_duration, say_duration
from .memory import Memory

VERBS = {"open_app", "open_url", "search", "youtube", "volume", "timer", "battery", "note", "remember", "forget"}
ALIASES = {
    "open": "open_app", "launch": "open_app", "app": "open_app", "openapp": "open_app",
    "url": "open_url", "browse": "open_url", "openurl": "open_url", "web": "search", "google": "search",
    "play": "youtube", "yt": "youtube", "vol": "volume", "remind": "timer", "save_note": "note",
}
_APP_NAME = re.compile(r"^[\w][\w .&'+-]{0,59}$")
_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", re.I)
MAX_TEXT = {"search": 200, "youtube": 200, "note": 1000, "remember": 300, "forget": 100}


class ActionRefused(ValueError):
    """The command did not pass the gate. The message is short enough to say out loud."""


@dataclass(frozen=True)
class Action:
    verb: str
    arg: str = ""
    seconds: int = 0  # timer

    def __str__(self) -> str:
        return f"{self.verb} {self.arg}".strip()


def parse(line: str) -> Action:
    line = " ".join(line.strip().removeprefix(">>").split())
    if not line:
        raise ActionRefused("empty command")
    verb, _, arg = line.partition(" ")
    verb = verb.lower().strip(":").replace("-", "_")
    verb = ALIASES.get(verb, verb)
    if verb == "open_app" and (arg.startswith(("http://", "https://")) or _DOMAIN.match(arg)):
        verb = "open_url"
    return check(Action(verb, arg.strip()))


def check(a: Action) -> Action:
    if a.verb not in VERBS:
        raise ActionRefused(f"I don't have a command called {a.verb}")
    arg = a.arg
    if a.verb == "open_app":
        name = re.sub(r"^(?:the)\s+|\s+(?:app|application)$", "", arg, flags=re.I).strip()
        if not _APP_NAME.match(name) or ".." in name:
            raise ActionRefused("that doesn't look like an app name")
        return Action("open_app", name)
    if a.verb == "open_url":
        if re.match(r"^[a-z][a-z0-9+.-]*://", arg, re.I):
            url = arg
        else:  # a site on this computer (localhost:3000) answers plain http; everything else, https
            local = re.match(r"^(localhost|127\.0\.0\.1)(:\d+)?(/|$)", arg, re.I)
            url = f"{'http' if local else 'https'}://{arg}"
        parts = urllib.parse.urlsplit(url)
        try:
            _ = parts.port  # raises on a malformed port
        except ValueError:
            raise ActionRefused("that web address looks wrong") from None
        host = parts.hostname or ""
        if parts.scheme.lower() not in {"http", "https"} or not ("." in host or host == "localhost"):
            raise ActionRefused("I only open web addresses")
        if "@" in parts.netloc or len(url) > 2000 or any(c.isspace() for c in url):
            raise ActionRefused("that web address looks unsafe")
        return Action("open_url", url)
    if a.verb in MAX_TEXT:
        if not arg:
            raise ActionRefused(f"{a.verb} needs some text")
        if len(arg) > MAX_TEXT[a.verb]:
            raise ActionRefused("that's too long")
        return Action(a.verb, arg)
    if a.verb == "volume":
        v = arg.lower().rstrip("%").strip()
        if v in {"up", "down", "mute", "unmute"}:
            return Action("volume", v)
        if v.isdigit() and 0 <= int(v) <= 100:
            return Action("volume", str(int(v)))
        raise ActionRefused("volume takes a number from 0 to 100, up, down, mute or unmute")
    if a.verb == "timer":
        parsed = parse_duration(arg)
        if not parsed:
            raise ActionRefused("I need a duration for the timer, up to a day")
        seconds, label = parsed
        return Action("timer", (label or "timer")[:60], seconds)
    if a.verb == "battery":
        return Action("battery")
    raise ActionRefused(f"I don't have a command called {a.verb}")  # pragma: no cover


def _run(argv: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


class Actions:
    def __init__(
        self,
        memory: Memory,
        say: Callable[[str], None],
        log: Callable[[str], None] = print,
        title: str = "Boss",
        enabled: bool = True,
        dry_run: bool = False,
    ) -> None:
        self.memory = memory
        self.say = say  # used by timers, which finish later
        self.log = log
        self.title = title
        self.enabled = enabled
        self.dry_run = dry_run
        self.system = platform.system()
        self.timers: list[threading.Timer] = []

    def run(self, line: str) -> str | None:
        """Run one command line. Returns something to say (a result or a refusal), or None."""
        try:
            action = parse(line)
        except ActionRefused as e:
            self.log(f"refused: {line.strip()} ({e})")
            return f"I couldn't do that: {e}."
        if not self.enabled:
            self.log(f"actions are off, skipped: {action}")
            return None
        desc = str(action)
        if action.verb == "timer":
            desc = f"timer {say_duration(action.seconds)}" + (f" ({action.arg})" if action.arg != "timer" else "")
        if self.dry_run:
            self.log(f"dry run, would run: {desc}")
            return None
        self.log(desc)
        try:
            return getattr(self, f"_run_{action.verb}")(action)
        except (OSError, subprocess.SubprocessError) as e:
            self.log(f"{action.verb} failed: {type(e).__name__}: {e}")
            return f"Sorry {self.title}, that didn't work."

    # ---- the commands -------------------------------------------------

    def _run_open_app(self, a: Action) -> str | None:
        if self.system == "Darwin":
            r = _run(["open", "-a", a.arg])
            return None if r.returncode == 0 else f"I couldn't find an app called {a.arg}."
        if self.system == "Windows":
            os.startfile(a.arg)  # type: ignore[attr-defined]  # Windows only
            return None
        exe = shutil.which(a.arg) or shutil.which(a.arg.lower().replace(" ", "-"))
        if not exe:
            return f"I couldn't find an app called {a.arg}."
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return None

    def _run_open_url(self, a: Action) -> str | None:
        webbrowser.open(a.arg)
        return None

    def _run_search(self, a: Action) -> str | None:
        webbrowser.open("https://www.google.com/search?" + urllib.parse.urlencode({"q": a.arg}))
        return None

    def _run_youtube(self, a: Action) -> str | None:
        webbrowser.open("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": a.arg}))
        return None

    def _run_volume(self, a: Action) -> str | None:
        if self.system == "Darwin":
            if a.arg in {"mute", "unmute"}:
                _run(["osascript", "-e", f"set volume {'with' if a.arg == 'mute' else 'without'} output muted"])
                return None
            level = a.arg
            if a.arg in {"up", "down"}:
                now = _run(["osascript", "-e", "output volume of (get volume settings)"]).stdout.strip()
                current = int(now) if now.isdigit() else 50
                level = str(max(0, min(100, current + (10 if a.arg == "up" else -10))))
            _run(["osascript", "-e", f"set volume output volume {int(level)}"])
            return None
        if shutil.which("pactl"):
            sink = "@DEFAULT_SINK@"
            if a.arg in {"mute", "unmute"}:
                _run(["pactl", "set-sink-mute", sink, "1" if a.arg == "mute" else "0"])
            else:
                value = {"up": "+10%", "down": "-10%"}.get(a.arg, f"{a.arg}%")
                _run(["pactl", "set-sink-volume", sink, value])
            return None
        return f"I can't change the volume on this computer yet, {self.title}."

    def _run_timer(self, a: Action) -> str | None:
        label = a.arg if a.arg.lower() != "timer" else ""

        def done() -> None:
            self._chime()
            self.log(f"⏰ timer done: {label or say_duration(a.seconds)}")
            self.say(f"{self.title}, your {label + ' ' if label else ''}timer is done.")

        t = threading.Timer(a.seconds, done)
        t.daemon = True
        t.start()
        self.timers.append(t)
        return None

    def _chime(self) -> None:
        sound = Path("/System/Library/Sounds/Glass.aiff")
        if self.system == "Darwin" and sound.exists():
            subprocess.Popen(["afplay", str(sound)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _run_battery(self, a: Action) -> str | None:
        level, state = read_battery(self.system)
        if level is None:
            return "I can't read a battery on this computer."
        tail = {"charging": " and charging", "charged": " and fully charged", "discharging": ""}.get(state, "")
        return f"Battery is at {level} percent{tail}."

    def _run_note(self, a: Action) -> str | None:
        self.memory.add_note(a.arg)
        return None

    def _run_remember(self, a: Action) -> str | None:
        self.memory.remember(a.arg)
        return None

    def _run_forget(self, a: Action) -> str | None:
        n = self.memory.forget(a.arg)
        return None if n else "I didn't have anything like that remembered."


def read_battery(system: str | None = None) -> tuple[int | None, str]:
    system = system or platform.system()
    try:
        if system == "Darwin":
            out = _run(["pmset", "-g", "batt"], timeout=5).stdout
            m = re.search(r"(\d{1,3})%;\s*([a-z ]+)", out)
            if m:
                return int(m.group(1)), m.group(2).strip()
        elif system == "Linux":
            for bat in sorted(Path("/sys/class/power_supply").glob("BAT*")):
                level = int((bat / "capacity").read_text().strip())
                state = (bat / "status").read_text().strip().lower()
                return level, {"full": "charged"}.get(state, state)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None, ""
