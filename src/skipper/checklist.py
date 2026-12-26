"""What he did, as a plain checklist line ("✓ Opened Notes", '✓ Clicked "Save"') instead of his action
names ("open_app Notes", "click at 340,220"): review S3. Steps that change nothing you'd notice (waiting,
moving the pointer, pointing) get no line."""

from __future__ import annotations

import re
from urllib.parse import urlparse

DONE = "\u2713"  # ✓

_MODIFIERS = {"ctrl": "\u2303", "control": "\u2303", "alt": "\u2325", "option": "\u2325", "opt": "\u2325",
              "shift": "\u21e7", "cmd": "\u2318", "command": "\u2318", "meta": "\u2318", "super": "\u2318"}
_ORDER = "\u2303\u2325\u21e7\u2318"  # how macOS writes them: ⌃⌥⇧⌘
_KEYS = {"return": "Return", "enter": "Return", "escape": "Esc", "esc": "Esc", "tab": "Tab", "space": "Space",
         "delete": "Delete", "backspace": "Delete", "forwarddelete": "Forward Delete", "up": "\u2191",
         "down": "\u2193", "left": "\u2190", "right": "\u2192", "pageup": "Page Up", "pagedown": "Page Down",
         "home": "Home", "end": "End"}


def keys_label(combo: str) -> str:
    """cmd+shift+4 -> ⇧⌘4, cmd+t -> ⌘T, return -> Return."""
    mods, key = [], ""
    for part in (p.strip().lower() for p in re.split(r"\+", combo or "") if p.strip()):
        if part in _MODIFIERS:
            mods.append(_MODIFIERS[part])
        else:
            key = _KEYS.get(part.replace(" ", "").replace("_", ""), part.upper() if len(part) == 1 else part.title())
    return "".join(sorted(set(mods), key=_ORDER.index)) + key


def short(text: str, n: int = 40) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1] + "\u2026"


def site(url: str) -> str:
    """https://www.amazon.in/s?k=mug -> amazon.in"""
    host = urlparse(url if "://" in url else f"https://{url}").netloc or url
    return host.removeprefix("www.")


def screen_line(do: str, text: str = "", target: str = "") -> str:
    """One of his screen actions, done. "" for those that get no line."""
    named = f" \u201c{short(target)}\u201d" if target else ""
    line = {
        "click": f"Clicked{named}", "double_click": f"Double-clicked{named}", "right_click": f"Right-clicked{named}",
        "drag": f"Dragged{named}", "type": f"Typed \u201c{short(text)}\u201d", "keys": f"Pressed {keys_label(text)}",
        "paste": f"Pasted \u201c{short(text)}\u201d", "copy": f"Copied \u201c{short(text)}\u201d",
        "open_app": f"Opened {text}", "open_url": f"Opened {site(text)}", "scroll": f"Scrolled {text or 'down'}",
        "menu": "Chose " + " \u203a ".join(p.strip() for p in text.replace("\u203a", ">").split(">")),
    }.get(do, "")
    return f"{DONE} {line}" if line else ""


def action_line(verb: str, arg: str = "") -> str:
    """One of the chat brain's >> lines, done."""
    line = {
        "open_app": f"Opened {arg}", "open_url": f"Opened {site(arg)}",
        "search": f"Searched the web for \u201c{short(arg)}\u201d",
        "play": f"Opened a YouTube video for \u201c{short(arg.partition('|')[0].strip())}\u201d",
        "youtube": f"Opened YouTube for \u201c{short(arg)}\u201d", "volume": f"Volume: {arg}",
        "battery": "Checked the battery", "note": f"Saved a note: \u201c{short(arg)}\u201d",
        "remember": f"Remembered: \u201c{short(arg)}\u201d", "forget": f"Forgot: \u201c{short(arg)}\u201d",
        "calc": f"Worked out \u201c{short(arg)}\u201d",
        "brightness": f"Brightness: {arg}", "focus": f"Do Not Disturb {arg}",
        "screenshot": "Took a screenshot" + ("" if arg in {"", "screen"} else f" of the {arg}"),
        "findfile": f"Looked for \u201c{short(arg)}\u201d in your files",
        "trash": f"Moved {short(arg.rstrip('/').rsplit('/', 1)[-1])} to the Trash",
        "putback": f"Put back {short(arg)}" if arg else "Put back the last thing I moved to the Trash",
        "paste": f"Pasted \u201c{short(arg)}\u201d",
        "reminder": f"Added a reminder: \u201c{short(arg.rsplit('|', 1)[-1].strip())}\u201d",
        "event": f"Added to your calendar: \u201c{short(arg.rsplit('|', 1)[-1].strip())}\u201d",
        "agenda": "Read out today's events and reminders",
        "recap": "Said what he did today",
        "history": "Looked in the journal of what he did",
        "rename": (lambda old, _, new: f"Renamed {short(old.rstrip('/').rsplit('/', 1)[-1])} to {short(new)}")(
            *arg.partition("|")),
        "renames": f"Renamed the files in {short(arg.partition('|')[0].rstrip('/').rsplit('/', 1)[-1])}",
        "shortcut": f"Ran your shortcut \u201c{short(arg)}\u201d",
        # the field, not its value: this line is shown in the panel and in Activity
        "jobprofile": f"Kept a detail for job applications: {arg.partition('|')[0].replace('_', ' ')}",
        "applied": f"Added to your job applications: {short(arg.replace('|', ', '))}",
        "prepare": f"Preparing in the background: {short(arg)}",
        "routine": f"Added a routine: {short(arg)}",
        "draft": "Wrote a mail for you to send" + (f" to {arg.split('|', 1)[0].strip()}"
                                                   if arg.split('|', 1)[0].strip() else ""),
        "toggle": {"dark on": "Dark mode on", "dark off": "Dark mode off", "wifi on": "Wi-Fi on",
                   "wifi off": "Wi-Fi off"}.get(arg, f"Switched {arg}"),
    }.get(verb, f"{verb.replace('_', ' ')} {arg}".strip())
    return f"{DONE} {line}"
