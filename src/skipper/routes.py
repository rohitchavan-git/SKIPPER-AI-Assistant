"""The surest way first (#4): what doesn't need the screen isn't done on the screen.

    a command (macOS itself, AppleScript)  ->  one of your Shortcuts  ->  Accessibility  ->  the screenshot

The brain picks the way, but it sometimes sends a plain job to the screen ("turn on dark mode", "set the volume to
40"). `surest` finds the command that does the same, so it takes a moment instead of a few looks and clicks, and
can be undone. Only a whole, simple request matches: anything more goes to the screen as before. After a switch, the
volume or the brightness, actions.py reads the setting back: he says it's done only if it is.
"""

from __future__ import annotations

import re
import subprocess

# What may replace screen work: quick, harmless, and the same thing as doing it by hand. Not open_app: "open the File
# menu" and "open the Downloads folder" aren't apps. Not timer: "in Clock" may be the point.
SURE = {"volume", "brightness", "toggle", "battery", "screenshot"}
_WHERE = re.compile(r"^(?:in|on|from|using|with) (?:the )?(?:system (?:settings|preferences)|settings|control cent(?:er|re)|"
                    r"menu bar|finder|spotlight|launchpad|dock|mac)\s*,?\s+", re.IGNORECASE)


def surest(task: str, wake_word: str = "rohit") -> str:
    """The command that does this screen task, or ""."""
    from .instant import match

    task = _WHERE.sub("", " ".join((task or "").split())).strip()
    if not task or len(task) > 80:
        return ""
    quick = match(task, wake_word=wake_word)
    if quick is None or quick.exit or quick.stop or len(quick.actions) != 1:
        return ""
    line = quick.actions[0]
    return line if line.partition(" ")[0] in SURE else ""


# ---- your Shortcuts --------------------------------------------------------------------------------


def shortcut_names(run) -> list[str]:
    try:
        return [n.strip() for n in run(["shortcuts", "list"]).stdout.splitlines() if n.strip()]
    except (OSError, subprocess.SubprocessError):
        return []


def find_shortcut(words: str, names: list[str]) -> tuple[str, list[str]]:
    """The Shortcut with this name, whatever its capitals; else "" and those that have all the words."""
    low = " ".join((words or "").lower().split())
    exact = next((n for n in names if " ".join(n.lower().split()) == low), "")
    if exact:
        return exact, []
    parts = re.findall(r"\w+", low)
    return "", [n for n in names if parts and all(p in n.lower() for p in parts)][:3]
