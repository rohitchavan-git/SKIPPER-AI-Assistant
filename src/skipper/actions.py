"""Commands he can run on the computer, and the gate every command passes.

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
import time
import urllib.parse
import uuid
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .checklist import DONE, action_line
from .durations import parse_duration, say_duration
from .languages import phrase
from .memory import Memory

VERBS = {"open_app", "open_url", "search", "youtube", "play", "volume", "timer", "battery", "note", "remember", "forget",
         "calc", "brightness", "focus", "screenshot", "findfile", "trash", "putback", "paste", "toggle", "clear",
         "reminder", "event", "draft", "agenda", "routine", "rename", "renames", "shortcut", "recap", "history", "jobprofile", "applied",
         "prepare"}
ALIASES = {
    "open": "open_app", "launch": "open_app", "app": "open_app", "openapp": "open_app",
    "url": "open_url", "browse": "open_url", "openurl": "open_url", "web": "search", "google": "search",
    "yt": "youtube", "vol": "volume", "remind": "timer", "save_note": "note",
    "calculate": "calc", "math": "calc", "compute": "calc",
    "dnd": "focus", "donotdisturb": "focus", "do_not_disturb": "focus", "screencapture": "screenshot",
    "find_file": "findfile", "locate": "findfile", "bright": "brightness",
    "delete": "trash", "remove": "trash", "bin": "trash", "rm": "trash", "put_back": "putback", "restore": "putback",
    "untrash": "putback", "reminders": "reminder", "add_reminder": "reminder", "calendar": "event",
    "add_event": "event", "mv": "rename", "rename_file": "rename", "rename_many": "renames", "rename_files": "renames",
    "run_shortcut": "shortcut", "shortcuts": "shortcut", "today": "agenda", "brief": "agenda", "summary": "recap", "past": "history", "pasttasks": "history", "done_today": "recap", "schedule": "routine", "routines": "routine",
    "job_profile": "jobprofile", "jobdetail": "jobprofile", "applied_to": "applied",
    "maildraft": "draft", "mail_draft": "draft", "email": "draft", "mail": "draft",
    "background": "prepare", "get_ready": "prepare",
    "clear_screen": "clear", "cleardrawings": "clear", "clear_drawings": "clear",
}
_APP_NAME = re.compile(r"^[\w\u0900-\u097F][\w\u0900-\u097F .&'+-]{0,59}$")  # Hindi and Marathi names too
_DOMAIN = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", re.I)
MAX_TEXT = {"search": 200, "youtube": 200, "play": 230, "note": 1000, "remember": 300, "forget": 100, "calc": 200, "findfile": 80,
            "putback": 80, "paste": 20000, "reminder": 260, "event": 260, "draft": 5400,
            "routine": 360, "applied": 220, "prepare": 400, "history": 100, "shortcut": 80}
# System switches he flips with one line of AppleScript or a system tool (#4): what you say -> his name for it
TOGGLES = {"dark mode": "dark", "dark": "dark", "dark theme": "dark",
           "wifi": "wifi", "wi-fi": "wifi", "wi fi": "wifi", "wireless": "wifi"}
# Folders he never moves to the Trash, even when asked: your home folder's own, and his
KEEP_OUT = {"", "Desktop", "Documents", "Downloads", "Library", "Pictures", "Music", "Movies", "Applications", "Public",
            ".skipper", ".Trash"}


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
    if a.verb == "remember":  # an Aadhaar number is only ever kept masked, XXXX XXXX 1234 (#23)
        from .screen.safety import mask_aadhaar, text_risk

        if text_risk(arg) in {"it looks like an ID number", "it looks like an Aadhaar number"}:  # not a card
            masked = mask_aadhaar(arg)
            if masked != arg:
                return Action("remember", masked)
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
    if a.verb == "trash":
        path = arg.strip().strip("\"'")
        if not path.startswith(("/", "~")) or len(path) > 500 or "\n" in path or "/../" in f"{path}/":
            raise ActionRefused("trash needs the file's full path")
        return Action("trash", path)
    if a.verb == "rename":  # "<full path> | <new name>": in the same folder, never over another file (#15)
        path, _, name = arg.partition("|")
        path, name = path.strip().strip("\"'"), name.strip().strip("\"'")
        if not path.startswith(("/", "~")) or len(path) > 500 or "\n" in path or "/../" in f"{path}/":
            raise ActionRefused("rename needs the file's full path, then | and the new name")
        if not name or "/" in name or name in {".", ".."} or name.startswith(".") or len(name) > 255:
            raise ActionRefused("the new name must be a plain file name, without folders")
        return Action("rename", f"{path}|{name}")
    if a.verb == "renames":  # "<folder> | <the rule for the new names>": he shows every new name and asks (#15)
        folder, _, rule = arg.partition("|")
        folder, rule = folder.strip().strip("\"'").rstrip("/"), rule.strip()
        if not folder or not rule or len(folder) > 500 or len(rule) > 300 or ".." in folder.split("/"):
            raise ActionRefused("renames needs a folder, then | and how the new names should be")
        return Action("renames", f"{folder}|{rule}")
    if a.verb == "putback" and not arg:
        return Action("putback", "")
    if a.verb == "clear":  # his drawings on screen (Q15): nothing else is cleared; "last": only the newest
        return Action("clear", "last" if arg.strip().lower() in {"last", "latest", "newest"} else "")
    if a.verb == "agenda":  # today's (or tomorrow's) events and reminders, read only (#17)
        return Action("agenda", "tomorrow" if arg.strip().lower() in {"tomorrow", "kal", "कल", "उद्या"} else "")
    if a.verb == "recap":  # what he did for you today, from the journal (#17)
        return Action("recap", "")
    if a.verb == "toggle":
        m = re.fullmatch(r"(.+?)\s+(on|off)", arg.lower().strip())
        thing = TOGGLES.get(m.group(1).strip()) if m else None
        if not thing:
            raise ActionRefused("toggle takes dark mode or wifi, then on or off")
        return Action("toggle", f"{thing} {m.group(2)}")
    if a.verb == "jobprofile":  # "<field> | <value>": one detail for job applications (#22)
        from .jobs import JobError, field_name

        name, _, value = arg.partition("|")
        try:
            key = field_name(name)
        except JobError as e:
            raise ActionRefused(str(e)) from None
        if not value.strip():
            raise ActionRefused("jobprofile needs a field, then | and the value")
        return Action("jobprofile", f"{key}|{value.strip()}")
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
    if a.verb == "brightness":
        v = arg.lower().rstrip("%").strip()
        if v in {"up", "down"}:
            return Action("brightness", v)
        if v.isdigit() and 0 <= int(v) <= 100:
            return Action("brightness", str(int(v)))
        raise ActionRefused("brightness takes a number from 0 to 100, up or down")
    if a.verb == "focus":
        v = arg.lower().strip()
        if v in {"on", "off"}:
            return Action("focus", v)
        raise ActionRefused("Do Not Disturb is on or off")
    if a.verb == "screenshot":
        v = (arg.lower().strip() or "screen").removeprefix("the ")
        v = {"area": "selection", "region": "selection", "part": "selection", "whole screen": "screen"}.get(v, v)
        if v in {"screen", "window", "selection"}:
            return Action("screenshot", v)
        raise ActionRefused("a screenshot is of the screen, the window or a selection")
    raise ActionRefused(f"I don't have a command called {a.verb}")  # pragma: no cover


# Why a command can't be taken back (journal.py). Not listed: he can take it back (see Actions.undo).
_WHY = {"open_app": "app", "open_url": "web", "search": "web", "youtube": "web", "play": "web", "calc": "nothing",
        "findfile": "nothing", "putback": "nothing", "paste": "screen", "clear": "nothing", "draft": "draft",
        "agenda": "nothing", "recap": "nothing", "history": "nothing", "shortcut": "other", "prepare": "nothing"}


def _run(argv: list[str], timeout: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _run_input(argv: list[str], **kw) -> subprocess.CompletedProcess:
    """For osascript with the script on stdin (everyday.py)."""
    return subprocess.run(argv, **kw)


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
        self._timers: dict[str, threading.Timer] = {}  # by key, so a timer can be taken back
        self._rings: dict[str, tuple[str, float]] = {}  # by key: its label and when it rings (Activity, #11)
        self.lang = "en"  # the language of his replies to the request running now (the assistant sets it)
        self.journal = None  # journal.Journal: every command he runs, and how to take it back
        self._undo: dict | None = None  # set by a command that can be taken back
        self._record = True  # a command that changed nothing (a miss, a battery check) clears it
        # A task macOS gives no command for (Do Not Disturb without a shortcut): the assistant hands it to the
        # screen, where he does it as you would (#5)
        self.needs_screen = ""
        self._brightness = None  # basics.Brightness, made the first time
        self.keep = None  # keep.Keep: what he moved to the Trash, copies, drafts (#7); the assistant sets it
        self.private_mode: Callable[[], bool] = lambda: False  # Settings > Private: no new memories (#12)
        self.clear_drawings = None  # () -> how many: his circles, arrows and notes on screen (Q15); the assistant
        self.prepare: Callable[[str], object] | None = None  # work in the background, reading only (#16); the assistant
        self.rename_many: Callable[[Path, str], list[dict] | str] | None = None  # shows the new names and asks (#15)
        self.ask: Callable[[str], bool] = lambda question: False  # Yes or No, before one of your Shortcuts runs (#4)
        self.cancel_prepare: Callable[[str], bool] | None = None
        self.home = Path.home()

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
        done = action_line(action.verb, action.arg)  # "✓ Opened Notes", not "open_app Notes"
        if action.verb == "timer":
            desc = f"timer {say_duration(action.seconds)}" + (f" ({action.arg})" if action.arg != "timer" else "")
            done = f"{DONE} Timer set for {say_duration(action.seconds)}" + (
                f" ({action.arg})" if action.arg != "timer" else "")
        if self.dry_run and action.verb != "calc":  # a sum changes nothing: worked out even in a dry run
            self.log(f"dry run, would run: {desc}")
            return None
        later = {"calc", "renames", "shortcut", "play"}  # play says what it found; a sum logs its own line; the others ask first
        if action.verb not in later:
            self.log(done)
        self._undo, self._record, self.needs_screen = None, action.verb != "battery", ""
        try:
            result = getattr(self, f"_run_{action.verb}")(action)
            if self._record and action.verb in later - {"calc"}:
                self.log(done)
            if self._record and self.journal is not None:
                self.journal.add(done, undo=self._undo, why=_WHY.get(action.verb, "other"))
            return result
        except (OSError, subprocess.SubprocessError) as e:
            self.log(f"{action.verb} failed: {type(e).__name__}: {e}")
            return f"Sorry {self.title}, that didn't work."

    # ---- the commands -------------------------------------------------

    def _run_open_app(self, a: Action) -> str | None:
        from .fraud import app_name, remote_access

        app = remote_access(a.arg)
        if app:  # how "support" scams start: said every time, even when you asked (#21)
            self.say(phrase("fraud_remote_caution", self.lang, app=app_name(app)))
        if self.system == "Darwin":
            from . import apps

            name = apps.resolve(a.arg) or a.arg  # "chrome" → Google Chrome, "व्हॉट्सॲप" → WhatsApp
            r = _run(["open", "-a", name])
            if r.returncode == 0:
                return None
            like = apps.suggest(a.arg)
            self._record = False
            return f"I couldn't find an app called {a.arg}." + (f" Did you mean {' or '.join(like)}?" if like else "")
        if self.system == "Windows":
            os.startfile(a.arg)  # type: ignore[attr-defined]  # Windows only
            return None
        exe = shutil.which(a.arg) or shutil.which(a.arg.lower().replace(" ", "-"))
        if not exe:
            self._record = False
            return f"I couldn't find an app called {a.arg}."
        subprocess.Popen([exe], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return None

    def _run_calc(self, a: Action) -> str | None:
        from .calc import worked

        said, ok = worked(a.arg, self.lang)
        if ok:
            self.log(action_line("calc", a.arg))
        self._record = ok
        return said

    def _run_open_url(self, a: Action) -> str | None:
        webbrowser.open(a.arg)
        return None

    def _run_search(self, a: Action) -> str | None:
        webbrowser.open("https://www.google.com/search?" + urllib.parse.urlencode({"q": a.arg}))
        return None

    def _run_youtube(self, a: Action) -> str | None:
        webbrowser.open("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": a.arg}))
        return None

    def _run_play(self, a: Action) -> str | None:
        """Start a video: the first one YouTube finds, in the browser named after | (else your usual one)."""
        from .youtube import first_video

        what, _, browser = (part.strip() for part in a.arg.partition("|"))
        found = first_video(what)
        if found is None:  # the results, at least, and he says it isn't playing
            url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": what})
        else:
            url = f"https://www.youtube.com/watch?v={found[0]}"
        if not (browser and self.system == "Darwin" and self._open_in(browser, url)):
            webbrowser.open(url)
        if found is None:
            return phrase("play_results", self.lang, what=what)
        return phrase("playing", self.lang, what=found[1] or what)

    @staticmethod
    def _open_in(browser: str, url: str) -> bool:
        """Open an address in the browser you named. False when it isn't one, or isn't installed."""
        from .screen.safety import browser as is_browser
        from . import apps

        name = apps.resolve(browser) or browser
        return is_browser(name) and _run(["open", "-a", name, url]).returncode == 0

    def _run_volume(self, a: Action) -> str | None:
        if self.system == "Darwin":
            self._undo = self._volume_now()
            if a.arg in {"mute", "unmute"}:
                _run(["osascript", "-e", f"set volume {'with' if a.arg == 'mute' else 'without'} output muted"])
                return None
            level = a.arg
            if a.arg in {"up", "down"}:
                now = _run(["osascript", "-e", "output volume of (get volume settings)"]).stdout.strip()
                current = int(now) if now.isdigit() else 50
                level = str(max(0, min(100, current + (10 if a.arg == "up" else -10))))
            _run(["osascript", "-e", f"set volume output volume {int(level)}"])

            def heard() -> bool:  # some outputs (HDMI, a few headsets) have a volume of their own (#4)
                now = self._volume_now()
                return now is None or abs(now["level"] - int(level)) <= 3

            if not self._took(heard):
                self._record = False
                return phrase("volume_failed", self.lang)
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

        key = uuid.uuid4().hex[:8]

        def ring() -> None:
            self._timers.pop(key, None)
            self._rings.pop(key, None)
            done()

        t = threading.Timer(a.seconds, ring)
        t.daemon = True
        t.start()
        self.timers.append(t)
        self._timers[key] = t
        self._rings[key] = (f"Timer: {label}" if label else f"Timer for {say_duration(a.seconds)}", time.time() + a.seconds)
        self._undo = {"kind": "timer", "key": key}
        return None

    def running_timers(self) -> list[tuple[str, str, float]]:
        """Timers that haven't gone off: (key, label, when it rings)."""
        return [(key, *self._rings[key]) for key in list(self._timers) if key in self._rings]

    def keep_timers(self, old: "Actions") -> None:
        """Timers set before a setting changed: the same ones, so they still leave the list when they ring."""
        self.timers, self._timers, self._rings = old.timers, old._timers, old._rings

    def cancel_timer(self, key: str) -> bool:
        """Cancel, in the Activity window: the same as undoing the step that set it. False when it has gone off."""
        if self.journal is not None:
            step = next((s for s in self.journal.steps() if (s.undo or {}).get("key") == key), None)
            if step is not None:
                return self.undo(step)[0]
        return self._stop_timer(key)

    def _stop_timer(self, key: str) -> bool:
        t = self._timers.pop(key, None)
        self._rings.pop(key, None)
        alive = t is not None and t.is_alive()
        if t is not None:
            t.cancel()
        return alive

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

    def _run_brightness(self, a: Action) -> str | None:
        from .basics import Brightness, brightness_target

        if self.system != "Darwin":
            self._record = False
            return phrase("brightness_cant", self.lang)
        if self._brightness is None:
            self._brightness = Brightness()
        now = self._brightness.get()
        target = brightness_target(a.arg, now)
        if target is None or not self._brightness.set(target):
            self._record = False
            return phrase("brightness_cant", self.lang)
        if now is not None:
            self._undo = {"kind": "brightness", "level": round(now, 3)}
        return None

    def _run_focus(self, a: Action) -> str | None:
        from .basics import FOCUS_ON_SCREEN, focus_shortcut

        name = focus_shortcut(a.arg, _run) if self.system == "Darwin" else None
        if name and _run(["shortcuts", "run", name], timeout=30).returncode == 0:
            self._undo = {"kind": "focus", "state": "off" if a.arg == "on" else "on"}
            return phrase(f"focus_done_{a.arg}", self.lang)
        self._record = False
        self.needs_screen = FOCUS_ON_SCREEN[a.arg]
        return phrase("focus_on_screen", self.lang)

    def _run_screenshot(self, a: Action) -> str | None:
        from .basics import front_window_id, screenshot_argv, screenshot_folder, screenshot_name

        if self.system != "Darwin":
            self._record = False
            return phrase("shot_none", self.lang)
        folder = screenshot_folder(_run)
        path = folder / screenshot_name()
        window = front_window_id() if a.arg == "window" else None
        _run(screenshot_argv(a.arg, path, window), timeout=180 if a.arg == "selection" else 20)
        if not path.exists():  # cancelled with Esc, or no Screen Recording
            self._record = False
            return phrase("shot_none", self.lang) if a.arg != "selection" else None
        self._undo = {"kind": "file", "path": str(path)}
        return phrase("shot_saved", self.lang, where=folder.name)

    def _run_findfile(self, a: Action) -> str | None:
        from .basics import find_files

        found = find_files(a.arg, _run) if self.system == "Darwin" else []
        if not found:
            self._record = False
            return phrase("found_none", self.lang, q=a.arg)
        _run(["open", "-R", str(found[0].path)])
        more = phrase("found_more", self.lang, n=len(found) - 1) if len(found) > 1 else ""
        return phrase("found_file", self.lang, name=found[0].path.name, folder=found[0].folder, more=more)

    def _keeper(self):
        if self.keep is None:
            from .keep import Keep

            self.keep = Keep(Path.home() / ".skipper")
        return self.keep

    def _run_trash(self, a: Action) -> str | None:
        """To the Trash, never deleted, and on his list so "undo that" or "put back …" brings it back (#7)."""
        path = Path(a.arg).expanduser()
        if not self._inside_home(path):
            self._record = False
            return phrase("trash_refused", self.lang, name=path.name or str(path))
        if not path.exists():
            self._record = False
            return phrase("trash_missing", self.lang, name=path.name)
        ok, undo = self._keeper().trash(path)
        if not ok:
            self._record = False
            return phrase("trash_failed", self.lang, name=path.name)
        self._undo = undo
        return phrase("trashed", self.lang, name=path.name)

    def _inside_home(self, path: Path) -> bool:
        """A file of yours he may move or rename: inside your home folder, not one of its own folders, not
        Library, his folder or the Trash."""
        home = self.home.resolve()
        try:
            real = path.resolve()
            inside = real.is_relative_to(home) and real != home
        except (OSError, ValueError):
            return False
        if not inside:
            return False
        parts = real.relative_to(home).parts
        return not ((len(parts) == 1 and parts[0] in KEEP_OUT) or parts[0] in {"Library", ".skipper", ".Trash"})

    def _run_rename(self, a: Action) -> str | None:
        """A file renamed in its folder, never over another one, with undo (#15)."""
        old, name = a.arg.split("|", 1)
        path = Path(old).expanduser()
        if not self._inside_home(path):
            self._record = False
            return phrase("rename_refused", self.lang, name=path.name or str(path))
        if not path.exists():
            self._record = False
            return phrase("trash_missing", self.lang, name=path.name)
        if not Path(name).suffix and path.suffix and path.is_file():
            name += path.suffix  # "rename it to Budget 2027": the .xlsx stays
        new = path.with_name(name)
        if new.exists():
            self._record = False
            return phrase("rename_taken", self.lang, name=name)
        try:
            path.rename(new)
        except OSError:
            self._record = False
            return phrase("rename_failed", self.lang, name=path.name)
        self._undo = {"kind": "rename", "now": str(new), "was": str(path)}
        return phrase("renamed", self.lang, old=path.name, new=new.name)

    def _run_renames(self, a: Action) -> str | None:
        """Many files in one folder, once you've seen their new names and said yes (#15). One undo for all."""
        from .prepare import allowed

        name, rule = a.arg.split("|", 1)
        folder = Path(name).expanduser() if name.startswith(("/", "~")) else self.home / name
        self._record = False
        if not folder.is_dir():
            return phrase("trash_missing", self.lang, name=folder.name)
        if not allowed(folder, self.home):
            return phrase("rename_refused", self.lang, name=folder.name)
        if self.rename_many is None:
            return phrase("rename_failed", self.lang, name=folder.name)
        done = self.rename_many(folder.resolve(), rule)
        if isinstance(done, str):  # why nothing was renamed
            return done
        self._record = True
        self._undo = {"kind": "renames", "items": done}
        return phrase("renamed_many", self.lang, n=len(done), folder=folder.name)

    def _run_shortcut(self, a: Action) -> str | None:
        """One of your Shortcuts, by its name (#4). What it does is up to you, so he asks each time, and a spoken
        yes isn't enough: it may send something, or pay."""
        from .routes import find_shortcut, shortcut_names

        self._record = False
        names = shortcut_names(_run) if self.system == "Darwin" else []
        name, like = find_shortcut(a.arg, names)
        if not name:
            more = phrase("shortcut_like", self.lang, names=", ".join(like)) if like else ""
            return " ".join(x for x in (phrase("shortcut_none", self.lang, name=a.arg), more) if x)
        if not self.ask(f"{phrase('shortcut_ask', self.lang, name=name)} {phrase('no_undo', self.lang)}"):
            return phrase("wont", self.lang)
        if _run(["shortcuts", "run", name], timeout=120).returncode != 0:
            return phrase("shortcut_failed", self.lang, name=name)
        self._record = True
        return phrase("shortcut_ran", self.lang, name=name)

    def _run_putback(self, a: Action) -> str | None:
        keep = self._keeper()
        item = keep.find(a.arg)
        if item is None:
            self._record = False
            return phrase("putback_none", self.lang, q=a.arg or "")
        why = keep.put_back({"id": item.id, "was": item.was, "now": item.now})
        if why:
            self._record = False
            return phrase(f"putback_{why}", self.lang, name=item.name)
        self._undo = None  # putting it back is taken back by trashing it again: he asks you to say so
        return phrase("put_back", self.lang, name=item.name, folder=Path(item.was).parent.name or "/")

    def _run_paste(self, a: Action) -> str | None:
        """Put text where your cursor is in the app you're using, replacing what's selected (#4)."""
        from .screen.safety import text_risk
        from .selection import paste_into_front

        why = text_risk(a.arg)
        if why:
            self._record = False
            return phrase("wont_type", self.lang, why=why)
        if self.system != "Darwin" or not paste_into_front(a.arg):
            self._record = False
            return phrase("paste_failed", self.lang)
        return None

    def _run_reminder(self, a: Action) -> str | None:
        """A reminder in Reminders, with a time or without (#15). Undo deletes it."""
        from .everyday import EverydayError, add_reminder, split_reminder, when_words

        try:
            title, at = split_reminder(a.arg)
            if self.system != "Darwin":
                raise EverydayError("Reminders is on the Mac")
            rid = add_reminder(title, at, _run_input)
        except (EverydayError, OSError, subprocess.SubprocessError) as e:
            self._record = False
            return phrase("everyday_failed", self.lang, what="Reminders", why=str(e))
        if rid:
            self._undo = {"kind": "reminder", "id": rid}
        return phrase("reminder_added", self.lang, what=title, when=when_words(at))

    def _run_event(self, a: Action) -> str | None:
        """An event in your calendar (#15). Undo deletes it."""
        from .everyday import EverydayError, add_event, split_event, when_words

        try:
            title, at, minutes = split_event(a.arg)
            if self.system != "Darwin":
                raise EverydayError("Calendar is on the Mac")
            uid = add_event(title, at, minutes, _run_input)
        except (EverydayError, OSError, subprocess.SubprocessError) as e:
            self._record = False
            return phrase("everyday_failed", self.lang, what="Calendar", why=str(e))
        if uid:
            self._undo = {"kind": "event", "id": uid}
        return phrase("event_added", self.lang, what=title, when=when_words(at))

    def _run_draft(self, a: Action) -> str | None:
        """A mail, written and open in Mail for you to read and send (#15). He never sends it."""
        from .everyday import EverydayError, open_draft, split_draft
        from .screen.safety import text_risk

        try:
            to, subject, body = split_draft(a.arg)
            why = text_risk(f"{subject} {body}")
            if why:  # a card number or a password doesn't go into a mail he writes
                raise EverydayError(f"I won't write that: {why}")
            if self.system != "Darwin":
                raise EverydayError("Mail is on the Mac")
            open_draft(to, subject, body, _run_input)
        except (EverydayError, OSError, subprocess.SubprocessError) as e:
            self._record = False
            return phrase("everyday_failed", self.lang, what="Mail", why=str(e))
        if self.keep is not None:
            self.keep.draft(f"To: {to}\nSubject: {subject}\n\n{body}", "Mail")  # kept, in case the window closes
        return phrase("draft_open", self.lang, to=to or phrase("nobody_yet", self.lang))

    def _run_agenda(self, a: Action) -> str | None:
        """Today's events and the reminders due, read aloud: the heart of a morning brief (#17)."""
        self._record = False
        return self.agenda_text(a.arg)

    def agenda_text(self, day: str = "") -> str:
        """`day`: "" for today, or "tomorrow". Only reads, so work in the background may use it too."""
        from .everyday import EverydayError, agenda

        try:
            if self.system != "Darwin":
                raise EverydayError("Calendar and Reminders are on the Mac")
            events, reminders = agenda(_run_input, 1 if day == "tomorrow" else 0)
        except (EverydayError, OSError, subprocess.SubprocessError) as e:
            return phrase("everyday_failed", self.lang, what="Calendar", why=str(e))
        later = "_tomorrow" if day == "tomorrow" else ""
        if not events and not reminders:
            return phrase("agenda_empty" + later, self.lang)
        listed = ", ".join(f"{m // 60:02d}:{m % 60:02d} {t}" for m, t in events[:12])
        due = ", ".join(reminders[:10])
        parts = []
        if listed:
            parts.append(phrase("agenda_events" + later, self.lang, events=listed))
        if due:
            parts.append(phrase("agenda_reminders", self.lang, reminders=due))
        return " ".join(parts)

    def _run_recap(self, a: Action) -> str | None:
        """What he did for you today (the journal), for an end-of-day summary (#17)."""
        self._record = False
        return self.recap_text()

    def recap_text(self) -> str:
        done = [s for s in self.journal.today() if not s.undid] if self.journal is not None else []
        if not done:
            return phrase("did_none", self.lang)
        last = "; ".join(s.what for s in done[-5:][::-1])
        return phrase("did_today" if len(done) > 1 else "did_one", self.lang, n=len(done), last=last)

    def _run_history(self, a: Action) -> str | None:
        """What you asked him on earlier days, from the journal: by day, or by words (#12)."""
        self._record = False
        return self.history_text(a.arg)

    def history_text(self, about: str, now: float | None = None) -> str:
        from .journal import past_tasks

        if self.journal is None:
            return phrase("past_none", self.lang)
        found, day = past_tasks(self.journal, about, now)
        if not found:
            return phrase("past_none", self.lang)
        listed = "; ".join(f"{t.text}" if day else f"{t.text} ({time.strftime('%d/%m/%Y', time.localtime(t.t))})"
                           for t in found[:6])
        return phrase("past_tasks" if len(found) > 1 else "past_one", self.lang, n=len(found), what=listed)

    def _run_prepare(self, a: Action) -> str | None:
        """Work in the background that only reads, ready on a card when it's done (#16)."""
        item = self.prepare(a.arg) if self.prepare is not None else None
        if item is None:
            self._record = False
            return phrase("prepare_full" if self.prepare is not None else "prepare_cant", self.lang)
        self._undo = {"kind": "prepare", "id": getattr(item, "id", "")}
        return phrase("preparing", self.lang)

    def _run_routine(self, a: Action) -> str | None:
        """A routine he runs on his own ("every weekday at 8, brief me", #25). Undo removes it."""
        from .routines import RoutineError, Routines, split_routine

        try:
            at, days, request, ask, app = split_routine(a.arg)
            folder = app.removeprefix("folder:") if app.startswith("folder:") else ""
            r = Routines(self.memory.home).add(at, days, request, ask, "" if folder else app, folder)
        except (RoutineError, OSError) as e:
            self._record = False
            return phrase("routine_failed", self.lang, why=str(e))
        self._undo = {"kind": "routine", "id": r.id}
        return phrase("routine_added", self.lang, what=r.describe())

    def _jobs(self):
        from .jobs import Jobs

        return Jobs(self.memory.home, self.home)

    def _run_jobprofile(self, a: Action) -> str | None:
        """One of your details for job applications (#22). Undo puts the old one back."""
        from .jobs import FIELDS, PERSONAL, JobError

        if self.private_mode():
            self._record = False
            return phrase("private_no_memory", self.lang)
        name, value = a.arg.split("|", 1)
        try:
            key, kept, before = self._jobs().set(name, value)
        except (JobError, OSError) as e:
            self._record = False
            return phrase("job_failed", self.lang, why=str(e))
        self._undo = {"kind": "jobprofile", "field": key, "before": before}
        return phrase("job_saved", self.lang, what={**FIELDS, **PERSONAL}[key], value=kept)

    def _run_applied(self, a: Action) -> str | None:
        """A job you've applied for, on the list (#22). Undo takes it off."""
        from .jobs import JobError

        company, _, role = a.arg.partition("|")
        before = self._jobs().filled_entry(company, role)  # filled in, and now sent: undo makes it "filled in" again
        try:
            entry, new = self._jobs().add_applied(company, role)
        except (JobError, OSError) as e:
            self._record = False
            return phrase("job_failed", self.lang, why=str(e))
        if not new:
            self._record = False
            return phrase("job_applied_already", self.lang, what=entry.describe())
        self._undo = {"kind": "applied", "id": entry.id, "was": before}
        return phrase("job_applied", self.lang, what=entry.describe())

    def _run_clear(self, a: Action) -> str | None:
        """Take his drawings off the screen ("clear my screen", Q15). Nothing to undo: he can draw them again."""
        self._record = False
        n = self.clear_drawings(last=a.arg == "last") if self.clear_drawings is not None else 0
        return phrase("cleared" if n else "cleared_none", self.lang, n=n)

    def _run_toggle(self, a: Action) -> str | None:
        """Dark mode or Wi-Fi, on or off, with undo (#4)."""
        thing, state = a.arg.split()
        if self.system != "Darwin":
            self._record = False
            return phrase("toggle_failed", self.lang, what=thing)
        from .basics import get_switch, set_switch

        before = get_switch(thing, _run)
        if not set_switch(thing, state == "on", _run):
            self._record = False
            return phrase("toggle_failed", self.lang, what=phrase(f"switch_{thing}", self.lang))
        if not self._took(lambda: get_switch(thing, _run) in {None, state == "on"}):  # said done only when it is (#4)
            self._record = False
            return phrase("toggle_failed", self.lang, what=phrase(f"switch_{thing}", self.lang))
        if before is not None:
            self._undo = {"kind": "toggle", "thing": thing, "on": before}
        say = phrase(f"switch_{thing}_{state}", self.lang)
        return say

    @staticmethod
    def _took(check: Callable[[], bool], tries: int = 6, every: float = 0.25) -> bool:
        """Read a setting back until it says what was asked, for a moment: some take a while to change."""
        for i in range(tries):
            if check():
                return True
            if i + 1 < tries:
                time.sleep(every)
        return False

    def _run_note(self, a: Action) -> str | None:
        self._undo = {"kind": "note", "line": self.memory.add_note(a.arg)}
        return None

    def _run_remember(self, a: Action) -> str | None:
        from .screen.safety import text_risk

        why = text_risk(a.arg)  # a card, Aadhaar or PAN number, a password, a code: never kept (#12)
        if why:
            self._record = False
            return phrase("wont_remember", self.lang, why=why)
        if self.private_mode():
            self._record = False
            return phrase("private_no_memory", self.lang)
        from .memory import split_project

        before, origins = self.memory.facts(), self.memory._about()
        project, fact = split_project(a.arg)  # "for Skipper | ...": only when that project comes up (#12)
        by = getattr(self.journal, "by", "") if self.journal is not None else ""
        self.memory.remember(fact, source=f"{by} asked" if by else "you asked", project=project)
        self._undo = _facts_change(before, self.memory.facts(), origins)
        if "XXXX XXXX " in a.arg:  # an Aadhaar number, masked at the gate (#23)
            return phrase("remembered_masked", self.lang, what=a.arg)
        return None

    def _run_forget(self, a: Action) -> str | None:
        before, origins = self.memory.facts(), self.memory._about()
        n = self.memory.forget(a.arg)
        if not n:
            self._record = False
            return "I didn't have anything like that remembered."
        self._undo = _facts_change(before, self.memory.facts(), origins)
        return None

    # ---- taking a step back -------------------------------------------

    def undo(self, step) -> tuple[bool, str]:
        """Take back one journal step. Returns (taken back?, why not): why is "gone" when what it changed
        isn't there any more (the note was edited away, the timer went off), else the step's own reason."""
        u = step.undo or {}
        kind = u.get("kind")
        try:
            if kind == "note":
                ok = self.memory.remove_note(str(u.get("line", "")))
            elif kind == "facts":
                self.memory.put_back([str(f) for f in u.get("added", [])], [str(f) for f in u.get("removed", [])],
                                     u.get("origins"))
                ok = True
            elif kind == "volume":
                ok = self._set_volume(u)
            elif kind == "brightness":
                from .basics import Brightness

                self._brightness = self._brightness or Brightness()
                ok = self._brightness.set(float(u.get("level", 0.5)))
            elif kind == "focus":
                from .basics import focus_shortcut

                name = focus_shortcut(str(u.get("state", "off")), _run)
                ok = bool(name) and _run(["shortcuts", "run", name], timeout=30).returncode == 0
            elif kind == "file":  # something he made (a screenshot): to the Trash, where you can get it back
                ok = trash(Path(str(u.get("path", ""))))
            elif kind == "untrash":  # back from the Trash to where it was
                why = self._keeper().put_back(u)
                if why == "taken":
                    return False, "taken"
                ok = not why
            elif kind == "rename":  # back to its old name, unless something else took that name since
                now, was = Path(str(u.get("now", ""))), Path(str(u.get("was", "")))
                ok = now.exists() and not was.exists()
                if ok:
                    now.rename(was)
            elif kind == "renames":  # every name back, except where another file has taken one since
                from .renames import put_back

                ok = put_back(list(u.get("items", []))) > 0
            elif kind == "routine":
                from .routines import Routines

                ok = Routines(self.memory.home).remove(str(u.get("id", ""))) is not None
            elif kind == "jobprofile":
                self._jobs().put_back(str(u.get("field", "")), str(u.get("before", "")))
                ok = True
            elif kind == "applied":
                ok = self._jobs().remove_applied(str(u.get("id", "")), u.get("was"))
            elif kind == "reminder":
                from .everyday import delete_reminder

                ok = delete_reminder(str(u.get("id", "")), _run_input)
            elif kind == "event":
                from .everyday import delete_event

                ok = delete_event(str(u.get("id", "")), _run_input)
            elif kind == "toggle":
                from .basics import set_switch

                ok = set_switch(str(u.get("thing", "")), bool(u.get("on")), _run)
            elif kind == "restore_copy":  # the copy he kept before changing a file, put back over it
                ok = not self._keeper().restore(u)
            elif kind == "prepare":
                ok = self.cancel_prepare is not None and self.cancel_prepare(str(u.get("id", "")))
            elif kind == "timer":
                ok = self._stop_timer(str(u.get("key", "")))
            else:
                return False, step.why or "other"
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            self.log(f"undo failed: {type(e).__name__}: {e}")
            return False, "failed"
        if not ok:
            return False, "gone"
        self.log(f"\u21b6 Undid: {step.what}")
        if self.journal is not None:
            self.journal.add(f"\u21b6 Undid: {step.what}", undid=step.id)
        return True, ""

    def _volume_now(self) -> dict | None:
        try:
            out = _run(["osascript", "-e", "get volume settings"], timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        level = re.search(r"output volume:(\d+)", out)
        muted = re.search(r"output muted:(true|false)", out)
        if not level:
            return None
        return {"kind": "volume", "level": int(level.group(1)), "muted": bool(muted and muted.group(1) == "true")}

    def _set_volume(self, u: dict) -> bool:
        if self.system != "Darwin":
            return False
        level = max(0, min(100, int(u.get("level", 50))))
        mute = "with" if u.get("muted") else "without"
        r = _run(["osascript", "-e", f"set volume output volume {level}", "-e", f"set volume {mute} output muted"])
        return r.returncode == 0


def trash(path: Path) -> bool:
    """Move a file to the Trash (Put Back works), never delete it."""
    if not path.exists():
        return False
    try:
        from Foundation import NSURL, NSFileManager

        ok, _url, _err = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
            NSURL.fileURLWithPath_(str(path)), None, None)
        return bool(ok)
    except Exception:
        return False


def _facts_change(before: list[str], after: list[str], origins: dict) -> dict:
    removed = [f for f in before if f not in after]
    return {"kind": "facts", "added": [f for f in after if f not in before], "removed": removed,
            "origins": {f: origins[f] for f in removed if f in origins}}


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
