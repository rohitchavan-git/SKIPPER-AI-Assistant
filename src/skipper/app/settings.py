"""The panel's settings: the choices it offers, and saving them to ~/.skipper/.env.

Each setting is a Config field, saved as SKIPPER_<FIELD>=value so `skipper` in a terminal
uses the same choices. Saving keeps your other lines and comments as they are.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, replace
from pathlib import Path

from ..languages import LANGUAGE_NAMES
from ..config import OLD_PREFIX, ON_SCREEN, PREFIX
from ..modes import BUILT_IN, Modes
from ..screen.hands import KEYCODES, parse_keys

HEADER = "# SKIPPER settings (skipper reads these on start)"
OLD_HEADER = "# FRIDAY settings (friday reads these on start)"  # before 0.15


@dataclass(frozen=True)
class Setting:
    field: str  # the Config field
    label: str
    choices: tuple[tuple[str, str], ...]  # (what you see, the value saved)
    note: str = ""

    @property
    def env(self) -> str:
        return f"{PREFIX}{self.field.upper()}"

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
), "With Full access he still asks before paying, and before sending once he's read a page or a mail. "
   "Esc twice stops him.")
LANGUAGE = Setting("language", "Language you speak", _languages())


def _reply_languages() -> tuple[tuple[str, str], ...]:
    first = [("English", "en"), ("Same as you speak", "same"), ("हिन्दी  Hindi", "hi"), ("मराठी  Marathi", "mr"),
             ("Hinglish", "hinglish")]
    shown = {v for _, v in first}
    rest = [(f"{own}  {english}" if own != english else english, code)
            for code, (english, own) in LANGUAGE_NAMES.items() if code not in shown]
    return tuple(first + rest)


REPLY_LANGUAGE = Setting("reply_language", "Reply language", _reply_languages(),
                         "He understands whatever you speak; this is the language he answers in.")
VOICE = Setting("tts", "Voice", (("Automatic: Rishi, or Daniel", "system"),
                                 ("Sarvam, for Hindi and Marathi", "sarvam")),
                "The voices on this Mac; add more in System Settings > Accessibility > Read & Speak. Sarvam's voice "
                "needs your Sarvam key, and what he says goes to Sarvam.")
RESPONSES = Setting("responses", "Responses", (("Automatic", "automatic"), ("Prefer spoken responses", "spoken"),
                                               ("Prefer silent responses", "silent")),
                    "Automatic: speak and he answers aloud, type and he answers on screen only. The panel always "
                    "shows what he says.")


def with_your_voices(setting: Setting, voices: list[tuple[str, str]]) -> Setting:
    """Settings > Voice, with the voices on this Mac (speech/tts.py, mac_voices)."""
    from ..speech.tts import voices_to_pick

    if setting.field != "tts":
        return setting
    first, *rest = setting.choices
    return replace(setting, choices=(first, *voices_to_pick(voices), *rest))


EARS = Setting("stt", "Your voice is understood", (("On this Mac", "auto"), ("By Sarvam, for Hindi and Marathi", "sarvam")),
               "On this Mac: your voice never leaves it. Sarvam: your recordings go to Sarvam, on your own key "
               "(in Terminal: skipper key set sarvam).")


def shown_choice(setting: Setting, value: str) -> str | None:
    """The choice to show for a value saved in .env or given in Terminal; None when none of them is true."""
    if value in {v for _, v in setting.choices}:
        return value
    vendor = (value or "").split(":")[0]
    if setting.field == "tts":
        if vendor == "sarvam":
            return vendor
        return "system" if vendor in ON_SCREEN | {"system", "openai", "elevenlabs"} else None  # off: no voice at all
    if setting.field == "stt":  # never "On this Mac" for ears that send your voice elsewhere
        return vendor if vendor == "sarvam" else "auto" if vendor in {"mlx", "local", "whisper", "whisper-local"} else None
    return None


SPEED = Setting("speed", "Model speed", (("Default", "default"), ("Fastest", "fastest")),
                "Fastest thinks less before it answers.")
MOUSE = Setting("mouse_speed", "Mouse speed", (("Fast", "fast"), ("Slower, so you can follow", "slow")))
TAKEOVER = Setting("takeover", "When you take over", (("He waits, then carries on", "wait"), ("He stops", "stop")),
                   "Move the mouse or type in another app and he lets go at once. Waiting: he picks up again "
                   "once you've been still for 2 seconds. Esc twice or Stop always stops him.")
POINTER = Setting("pointer", "Your pointer", (("Stays where you left it, when he can", "keep"),
                                              ("Moves to every click", "move")),
                  "He presses buttons and fills in fields through Accessibility; other clicks still move it.")
EARLY = Setting("act_while_talking", "Start while you talk", (("On", "on"), ("Off", "off")),
                "Your words appear as you speak, and the app you name (\u201copen Notes and \u2026\u201d) "
                "opens before you finish.")
KEEP = Setting("keep_focus", "Keep the keyboard in SKIPPER", (("Off", "off"), ("On", "on")),
               "While he works you can go on typing to him; his own keys go straight to the app he is "
               "using. The shortcut moves the keyboard between him and your app either way.")
LISTEN = Setting("listen_while_working", "Voice while he works", (("On", "on"), ("Off", "off")),
                 "Say \u201cstop\u201d or \u201cRohit, \u2026\u201d to stop or redirect him, and answer him "
                 "questions by voice.")

HANDS_FREE = Setting("hands_free", "Listen for the wake word", (("Off", "off"), ("On", "on")),
                     "On: say \u201cHi Rohit, open Notes\u201d any time, with the panel closed. The microphone stays on, and "
                     "macOS shows its orange dot. What you say is read on this Mac, and anything without the wake word "
                     "is dropped at once. Off: press the microphone, then talk.")

WAKE_WORD_NOTE = ("Say it before a request: \u201cHi Rohit, open Notes\u201d, or just \u201cRohit\u201d, once Listen for the wake word is on. Type any name and press Return; "
                  "\u201chi\u201d or \u201chey\u201d in front always works. Hindi and Marathi spellings of it count too. "
                  "Empty goes back to Rohit.")

CHECKER = Setting("checker", "Second check", (("On", "on"), ("Off", "off")),
                  "With Full access, once he has read a page, a mail or a chat, a second brain that sees only your "
                  "request checks each step he'd take without asking. If it isn't sure, he asks you.")
TONE = Setting("tone", "Tone", (("Default", "default"), ("Warm", "warm"), ("Brief", "brief"), ("Formal", "formal")),
               "How he sounds, with either brain. He's honest in every tone.")
MODE = Setting("mode", "Mode", (("None", ""), *((name, name) for name in BUILT_IN)),
               "What you're busy with, so he answers for it. \u201cStudy mode\u201d and \u201cnormal mode\u201d work too. "
               "Your own modes: in Terminal, skipper modes.")


def with_your_modes(setting: Setting, home: Path) -> Setting:
    """Settings > Mode, with the modes you made."""
    if setting.field != "mode":
        return setting
    own = tuple((n, n) for n in Modes(home).own() if n not in BUILT_IN)
    return replace(setting, choices=setting.choices + own)


PRIVATE = Setting("private", "Private mode", (("Off", "off"), ("On", "on")),
                  "On: he remembers nothing new, and what he already remembers isn't sent to the brain. Undo and "
                  "Activity still work, without what you asked: they never leave your Mac.")
TEXT_SIZE = Setting("text_size", "Text size", (("Normal", "normal"), ("Large", "large"), ("Larger", "larger")),
                    "How big what he says in the panel is.")
NARRATE = Setting("narrate", "Narration", (("Steps that matter", "key"), ("Every step", "every")),
                  "While he works for you: speak the steps that change something, or every step.")
SUGGEST = Setting("suggest", "Suggestions", (("Quiet", "off"), ("Now and then", "some"), ("Chatty", "often")),
                  "A next step when a task ends, never while you're idle: Do it, Not now or Never for this.")
PAUSES = Setting("pauses", "Your pauses", (("He waits for the rest", "wait"), ("He answers right away", "answer")),
                 "Stop in the middle of a sentence (\u201copen Notes and \u2026\u201d) and he waits 2 seconds for the "
                 "rest. A finished sentence is answered right away either way.")
SPOKEN = Setting("spoken_replies", "Long replies aloud", (("The first sentences", "short"), ("All of it", "all")),
                 "When he answers aloud: he says the answer and the panel shows the rest. \u201cRead the "
                 "rest\u201d reads it out.")
SOUNDS = Setting("sounds", "Sounds", (("On", "on"), ("Off", "off")),
                 "Four short sounds: he's listening, he heard you, he needs you, he's done.")
FULL_ACCESS_APPS_NOTE = ("Full access only in these apps, such as \u201cNotes, TextEdit, Finder\u201d; in every other "
                         "app he asks first. Empty: every app.")


def clean_app_list(text: str) -> str:
    """"notes ,  TextEdit,,finder" -> "Notes, TextEdit, Finder": names kept as typed, spaces and repeats gone."""
    seen, out = set(), []
    for name in text.replace(";", ",").replace("\n", ",").split(","):
        name = " ".join(name.split())[:40]
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name if name != name.lower() else name.title())
    return ", ".join(out[:20])


BRIDGE = Setting("bridge", "Claude Code can ask him", (("Off", "off"), ("On", "on")),
                 "Claude Code hands his tasks through skipper mcp (see the README). Each one shows here, and only "
                 "you can answer his questions. While on, any program you run could do the same.")


def save(path: Path, updates: dict[str, str]) -> None:
    """Set SKIPPER_* lines in an .env file (keys are Config fields). An empty value removes the line,
    so the default applies. The rest of the file is kept; the change also applies to this process."""
    names = {f"{PREFIX}{k.upper()}": v for k, v in updates.items()}
    old_names = {OLD_PREFIX + k.removeprefix(PREFIX) for k in names}  # saved before 0.15: replaced
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = [HEADER]
    out, done = [], set()
    for line in lines:
        key = line.strip().partition("=")[0].strip().removeprefix("export ").strip()
        if line.strip() == OLD_HEADER:
            out.append(HEADER)
            continue
        if key in old_names and not line.lstrip().startswith("#"):
            continue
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
    for key in old_names:  # or an old name would come back when you clear a setting
        os.environ.pop(key, None)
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
SHORTCUT = Setting("shortcut", "Open SKIPPER", tuple((shortcut_label(c), c) for c in SHORTCUTS),
                   "If ⌃Space switches your keyboard language, pick another shortcut.")

# The settings window, part by part. The first has what Siri's settings on the Mac have, in their order; "Allow Siri
# when locked" is left out on purpose: he never listens while the Mac is locked.
SECTIONS: tuple[tuple[str, tuple[Setting, ...]], ...] = (
    ("Calling him and his answers", (HANDS_FREE, SHORTCUT, LANGUAGE, REPLY_LANGUAGE, VOICE, RESPONSES, SPOKEN, SUGGEST)),
    ("Hearing you", (EARS, EARLY, PAUSES, LISTEN)),
    ("Using your Mac", (CONTROL, CHECKER, MOUSE, POINTER, TAKEOVER, KEEP, NARRATE, BRIDGE)),
    ("The brain", (BRAIN, SPEED, TONE, MODE, PRIVATE)),
    ("The panel", (TEXT_SIZE, SOUNDS)),
)
SETTINGS = tuple(s for _, part in SECTIONS for s in part)
