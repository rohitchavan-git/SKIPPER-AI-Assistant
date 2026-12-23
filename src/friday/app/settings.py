"""The panel's settings: the choices it offers, and saving them to ~/.friday/.env.

Each setting is a Config field, saved as FRIDAY_<FIELD>=value so `friday` in a terminal
uses the same choices. Saving keeps your other lines and comments as they are.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..languages import LANGUAGE_NAMES
from ..screen.hands import KEYCODES, parse_keys


@dataclass(frozen=True)
class Setting:
    field: str  # the Config field
    label: str
    choices: tuple[tuple[str, str], ...]  # (what you see, the value saved)
    note: str = ""

    @property
    def env(self) -> str:
        return f"FRIDAY_{self.field.upper()}"

    def label_for(self, value: str) -> str:
        for label, v in self.choices:
            if v == value:
                return label
        return value


def _languages() -> tuple[tuple[str, str], ...]:
    first = [("Automatic: the language you use", ""), ("English", "en"), ("हिन्दी  Hindi", "hi"),
             ("मराठी  Marathi", "mr"), ("Hinglish", "hinglish")]
    shown = {v for _, v in first}
    rest = [(f"{own}  {english}" if own != english else english, code)
            for code, (english, own) in LANGUAGE_NAMES.items() if code not in shown]
    return tuple(first + rest)


BRAIN = Setting("model", "Brain", (
    ("ChatGPT, on your ChatGPT plan", "chatgpt"),
    ("Claude, on your Claude plan", "claude-code"),
), "Sign in once in Terminal: codex login for ChatGPT, claude auth login for Claude.")
CONTROL = Setting("control", "Using your Mac", (
    ("Full access: acts without asking", "full"),
    ("Asks before sending or deleting", "live"),
    ("Points only, never clicks", "guide"),
    ("Never looks at the screen", "off"),
), "With Full access she still asks before paying, and before sending once she's read a page or a mail. "
   "Esc twice stops her.")
LANGUAGE = Setting("language", "Language", _languages())
REPLIES = Setting("tts", "Replies", (("On screen", "screen"), ("Spoken aloud", "system")))
SPEED = Setting("speed", "Model speed", (("Default", "default"), ("Fastest", "fastest")),
                "Fastest thinks less before it answers.")
MOUSE = Setting("mouse_speed", "Mouse speed", (("Fast", "fast"), ("Slower, so you can follow", "slow")))
TAKEOVER = Setting("takeover", "When you take over", (("She waits, then carries on", "wait"), ("She stops", "stop")),
                   "Move the mouse or type in another app and she lets go at once. Waiting: she picks up again "
                   "once you've been still for 2 seconds. Esc twice or Stop always stops her.")
POINTER = Setting("pointer", "Your pointer", (("Stays where you left it, when she can", "keep"),
                                              ("Moves to every click", "move")),
                  "She presses buttons and fills in fields through Accessibility; other clicks still move it.")
EARLY = Setting("act_while_talking", "Start while you talk", (("On", "on"), ("Off", "off")),
                "Your words appear as you speak, and the app you name (\u201copen Notes and \u2026\u201d) "
                "opens before you finish.")
KEEP = Setting("keep_focus", "Keep the keyboard in FRIDAY", (("Off", "off"), ("On", "on")),
               "While she works you can go on typing to her; her own keys go straight to the app she is "
               "using. The shortcut moves the keyboard between her and your app either way.")
LISTEN = Setting("listen_while_working", "Voice while she works", (("On", "on"), ("Off", "off")),
                 "Say \u201cstop\u201d or \u201cFriday, \u2026\u201d to stop or redirect her, and answer her "
                 "questions by voice.")

BRIDGE = Setting("bridge", "Claude Code can ask her", (("Off", "off"), ("On", "on")),
                 "Claude Code hands her tasks through friday mcp (see the README). Each one shows here, and only "
                 "you can answer her questions. While on, any program you run could do the same.")


def save(path: Path, updates: dict[str, str]) -> None:
    """Set FRIDAY_* lines in an .env file (keys are Config fields). An empty value removes the line,
    so the default applies. The rest of the file is kept; the change also applies to this process."""
    names = {f"FRIDAY_{k.upper()}": v for k, v in updates.items()}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = ["# FRIDAY settings (friday reads these on start)"]
    out, done = [], set()
    for line in lines:
        key = line.strip().partition("=")[0].strip().removeprefix("export ").strip()
        if key in names and not line.lstrip().startswith("#"):
            if key not in done and names[key] != "":
                out.append(f"{key}={names[key]}")
            done.add(key)
            continue
        out.append(line)
    out += [f"{k}={v}" for k, v in names.items() if k not in done and v != ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(path)
    for key, value in names.items():  # what Config.load reads, for anything started from here
        if value:
            os.environ[key] = value
        else:
            os.environ.pop(key, None)


# ---- the shortcut ---------------------------------------------------------------------

_SYMBOLS = {"ctrl": "⌃", "alt": "⌥", "shift": "⇧", "cmd": "⌘"}
_ORDER = ("ctrl", "alt", "shift", "cmd")  # the order macOS shows them in
# Carbon modifier bits (Events.h) for RegisterEventHotKey
CARBON_MODS = {"cmd": 1 << 8, "shift": 1 << 9, "alt": 1 << 11, "ctrl": 1 << 12}


def shortcut_label(combo: str) -> str:
    """"ctrl+space" -> "⌃Space"."""
    mods, key = parse_keys(combo)
    name = key.upper() if len(key) == 1 else key.title()
    return "".join(_SYMBOLS[m] for m in _ORDER if m in mods) + name


def carbon_hotkey(combo: str) -> tuple[int, int]:
    """(virtual key code, Carbon modifier flags) for a shortcut. Raises ValueError without a modifier,
    so a plain key can never be taken from every app."""
    mods, key = parse_keys(combo)
    mods = mods - {"fn"}
    if not mods:
        raise ValueError(f"{combo!r} needs a modifier key such as ctrl")
    return KEYCODES[key], sum(CARBON_MODS[m] for m in mods)


SHORTCUTS = ("ctrl+space", "alt+space", "ctrl+alt+space", "cmd+shift+space", "ctrl+alt+f")
SHORTCUT = Setting("shortcut", "Open FRIDAY", tuple((shortcut_label(c), c) for c in SHORTCUTS),
                   "If ⌃Space switches your keyboard language, pick another shortcut.")

SETTINGS = (SHORTCUT, BRAIN, CONTROL, LANGUAGE, REPLIES, SPEED, MOUSE, TAKEOVER, POINTER, EARLY, KEEP, LISTEN,
            BRIDGE)
