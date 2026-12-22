"""Which display she looks at, when you have more than one.

Every look is a screenshot of one display: the one with the app you are using (its front window), or,
when that isn't known, the one with your pointer. The model can ask for another one ("display 2") when
what it needs is elsewhere. Positions are global screen points from the top left of the main display,
y down, as macOS's CoreGraphics counts them: a display to the left of the main one has a negative x, one
above it a negative y. Clicks, the pointer's ring and her steps all use these, so they land on whichever
display she is looking at.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Display:
    number: int  # 1 is the main display (the menu bar's), then the others, as macOS lists them
    x: float  # its top left, in global points
    y: float
    w: float  # its size in points
    h: float

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px < self.x + self.w and self.y <= py < self.y + self.h

    def overlap(self, x: float, y: float, w: float, h: float) -> float:
        dx = min(self.x + self.w, x + w) - max(self.x, x)
        dy = min(self.y + self.h, y + h) - max(self.y, y)
        return dx * dy if dx > 0 and dy > 0 else 0.0

    def distance(self, px: float, py: float) -> float:
        dx = max(self.x - px, 0.0, px - (self.x + self.w))
        dy = max(self.y - py, 0.0, py - (self.y + self.h))
        return (dx * dx + dy * dy) ** 0.5


def pick(displays: list[Display], window: tuple[float, float, float, float] | None = None,
         pointer: tuple[float, float] | None = None, number: int | None = None) -> Display:
    """The display to look at: the one asked for by number, else the one most of the front window is
    on, else the one with the pointer (or nearest to it), else the main one."""
    if not displays:
        raise ValueError("no displays")
    if number is not None:
        for d in displays:
            if d.number == number:
                return d
    if window is not None:
        best = max(displays, key=lambda d: d.overlap(*window))
        if best.overlap(*window) > 0:
            return best
    if pointer is not None:
        return min(displays, key=lambda d: d.distance(*pointer))
    return displays[0]


def describe(d: Display, count: int, chosen: bool = False) -> str:
    """For the model: which display this screenshot is."""
    why = "the one you asked for" if chosen else "the one with the app in front, or the pointer"
    return f"This is display {d.number} of {count} ({why})."


# ---- this Mac ------------------------------------------------------------------------------------------

def mac_displays() -> list[Display]:  # pragma: no cover - needs macOS
    """The displays in use, the main one first."""
    try:
        import Quartz

        err, ids, n = Quartz.CGGetActiveDisplayList(16, None, None)
        if err == 0 and n:
            main = Quartz.CGMainDisplayID()
            order = sorted(ids[:n], key=lambda i: i != main)
            out = []
            for k, i in enumerate(order, 1):
                b = Quartz.CGDisplayBounds(i)
                out.append(Display(k, b.origin.x, b.origin.y, b.size.width, b.size.height))
            return out
    except Exception:
        pass
    from .macos import display_size

    w, h = display_size()
    return [Display(1, 0.0, 0.0, w, h)]


def front_window(pid: int | None = None) -> tuple[float, float, float, float] | None:  # pragma: no cover
    """Where the front app's front window is (x, y, w, h), or None. Window positions need no permission."""
    try:
        import Quartz

        from .macos import front_pid

        pid = pid or front_pid()
        if not pid or pid == os.getpid():
            return None
        wins = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
            Quartz.kCGNullWindowID)
        for w in wins or ():  # front to back
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0:
                b = w.get("kCGWindowBounds") or {}
                if float(b.get("Width", 0)) > 40 and float(b.get("Height", 0)) > 40:
                    return float(b["X"]), float(b["Y"]), float(b["Width"]), float(b["Height"])
    except Exception:
        pass
    return None


def pointer_display() -> Display:  # pragma: no cover - needs macOS
    """The display with your pointer: where her captions go."""
    from .macos import cursor

    return pick(mac_displays(), pointer=cursor())
