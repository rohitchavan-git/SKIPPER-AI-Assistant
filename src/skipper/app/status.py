"""What he's doing, when the panel is hidden: the pill under the notch, the menu bar icon, and his sounds
(Q13, Q18). Only the decisions are here, so they can be tested; app/pill.py draws, app/sounds.py plays."""

from __future__ import annotations

WORKING = {"thinking", "acting", "guiding"}
NEEDS_YOU = {"asking", "asking money", "asking click", "paused"}

# The menu bar icon's mark beside the R: working, needs you, done (until you open the panel)
MARKS = {"working": "\u2026", "needs you": "!", "done": "\u2713", "": ""}

# Four short macOS sounds that match what's on screen (Q18): soft, and different enough to tell apart
SOUNDS = {"listen": "Tink", "heard": "Pop", "need": "Glass", "done": "Hero"}

PILL = {
    "thinking": "Thinking\u2026",
    "acting": "Working on it \u00b7 move the mouse to take over",
    "guiding": "Showing you how",
    "asking": "He needs your answer",
    "asking money": "He needs your answer \u00b7 a payment: in the panel",
    "asking click": "He needs your answer",
    "paused": "Your turn \u00b7 Continue when you're done",
}


TEXT_SIZES = {"normal": 1.0, "large": 1.2, "larger": 1.4}  # Settings > Text size (Q16)
PANEL_FONTS = {"you": 13, "reply": 16, "notes": 12}  # the panel's text, in points at Normal


def text_scale(value: str) -> float:
    return TEXT_SIZES.get((value or "").lower(), 1.0)


def panel_fonts(value: str) -> dict[str, float]:
    """The panel's font sizes for Settings > Text size."""
    scale = text_scale(value)
    return {k: round(v * scale, 1) for k, v in PANEL_FONTS.items()}


def mark(state: str, done: bool) -> str:
    """The menu bar icon's state: "working", "needs you", "done" or ""."""
    if state in NEEDS_YOU:
        return "needs you"
    if state in WORKING or state == "listening":
        return "working"
    return "done" if done else ""


def pill(state: str, task: str = "") -> str:
    """The pill's one line; "" hides it. A task's first words come after what he's doing."""
    line = PILL.get(state, "")
    if not line:
        return ""
    task = " ".join(task.split())
    if task and state in WORKING:
        task = task if len(task) <= 40 else task[:39].rstrip() + "\u2026"
        dot = " \u00b7 "
        line = line.split(dot)[0] + dot + task
    return line


def pill_buttons(state: str) -> tuple[str, ...]:
    """The pill's buttons. Never one that pays or approves: a payment is answered in the panel, with its Yes."""
    if state in {"asking", "asking click", "asking money"}:
        return ("Show me",)
    if state == "paused":
        return ("Continue", "Stop", "Show me")
    if state in {"acting", "guiding"}:
        return ("Stop",)
    return ()


def notify(before: str, after: str, panel_shown: bool, sharing: bool) -> str:
    """Whether to put the pill up as a notification, and what it says: "" for no. When a task ends or he needs
    you while the panel is hidden; never while you share your screen (it would show to everyone)."""
    if panel_shown or sharing:
        return ""
    if after in NEEDS_YOU and before not in NEEDS_YOU:
        return "needs you"
    if after == "idle" and before in WORKING | NEEDS_YOU:
        return "done"
    return ""


def sound(before: str, after: str) -> str:
    """Which of the four sounds a change of state plays, or ""."""
    if after == "listening" and before != "listening":
        return "listen"
    if before == "listening" and after == "thinking":
        return "heard"
    if after in NEEDS_YOU and before not in NEEDS_YOU:
        return "need"
    if after == "idle" and before in {"acting", "guiding"}:
        return "done"
    return ""


SHARING_WORDS = ("is sharing your screen", "you are screen sharing", "you're sharing", "you are sharing",
                 "stop share", "stop sharing", "screen sharing", "sharing your screen")


def sharing(window_names: list[str]) -> bool:
    """Is a meeting app sharing your screen? From the names of the windows on screen (Zoom's "Stop Share" bar,
    Meet's "… is sharing your screen", Teams' "You're sharing")."""
    for name in window_names:
        low = (name or "").lower()
        if any(w in low for w in SHARING_WORDS):
            return True
    return False


def window_names() -> list[str]:  # pragma: no cover - needs a Mac
    """The names of the windows on screen (needs Screen Recording, which he has to see)."""
    try:
        from Quartz import CGWindowListCopyWindowInfo, kCGNullWindowID, kCGWindowListOptionOnScreenOnly

        return [str(w.get("kCGWindowName") or "") for w in
                CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly, kCGNullWindowID) or []]
    except Exception:
        return []
