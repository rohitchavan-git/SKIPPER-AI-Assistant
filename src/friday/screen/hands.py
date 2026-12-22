"""Mouse and keyboard. Everything takes screen points.

MacHands posts CoreGraphics events (needs Accessibility for the terminal app).
The pointer glides to each target, quickly by default or slowly enough to
follow (`mouse_speed = "slow"`). Text is typed as Unicode, so it doesn't
depend on the keyboard layout. RecordingHands does nothing but remember the
calls, for dry runs and tests.
"""

from __future__ import annotations

import math
import time

# US layout virtual key codes (HIToolbox Events.h)
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12,
    "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23,
    "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34,
    "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46,
    ".": 47, "`": 50,
    "return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51, "delete": 51, "escape": 53, "esc": 53,
    "forwarddelete": 117, "home": 115, "end": 119, "pageup": 116, "pagedown": 121,
    "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101,
    "f10": 109, "f11": 103, "f12": 111,
}
MODIFIERS = {
    "cmd": 0x100000, "command": 0x100000, "meta": 0x100000, "super": 0x100000,
    "shift": 0x20000,
    "ctrl": 0x40000, "control": 0x40000,
    "alt": 0x80000, "option": 0x80000, "opt": 0x80000,
    "fn": 0x800000,
}
CANONICAL_MOD = {"command": "cmd", "meta": "cmd", "super": "cmd", "control": "ctrl", "option": "alt", "opt": "alt"}
KEY_NAMES = {"esc": "escape", "enter": "return", "del": "delete", "backspace": "delete",  # one key on a Mac
             "arrowleft": "left", "arrowright": "right",
             "arrowup": "up", "arrowdown": "down", "pgup": "pageup", "pgdn": "pagedown"}


def parse_keys(combo: str) -> tuple[frozenset[str], str]:
    """'Cmd+Shift+T' -> ({'cmd', 'shift'}, 't'). Raises ValueError for unknown keys."""
    parts = [p.strip().lower() for p in combo.replace(" ", "").split("+") if p.strip()]
    if not parts:
        raise ValueError("no keys given")
    *mods, key = parts
    key = KEY_NAMES.get(key, key)
    names = set()
    for m in mods:
        if m not in MODIFIERS:
            raise ValueError(f"{m} isn't a modifier key")
        names.add(CANONICAL_MOD.get(m, m))
    if key not in KEYCODES:
        raise ValueError(f"I don't know the key {key!r}")
    return frozenset(names), key


def _ease(t: float) -> float:
    return 0.5 - math.cos(math.pi * t) / 2


class MacHands:
    def __init__(self, mouse_speed: str = "fast") -> None:
        from . import macos

        self.mac = macos
        self.glide_s = 0.6 if mouse_speed == "slow" else 0.12
        self.busy = False  # True while FRIDAY is moving the pointer
        self.last: tuple[float, float] = macos.cursor()

    def ready(self) -> str | None:
        if not self.mac.can_control():
            return ("I need Accessibility permission to click and type: System Settings > Privacy & Security > "
                    "Accessibility, turn on your terminal app, then restart it.")
        return None

    def position(self) -> tuple[float, float]:
        return self.mac.cursor()

    def _glide(self, x: float, y: float, kind: int, button: int = 0) -> None:
        x0, y0 = self.mac.cursor()
        steps = max(1, int(self.glide_s / 0.012))
        for i in range(1, steps + 1):
            t = _ease(i / steps)
            px, py = x0 + (x - x0) * t, y0 + (y - y0) * t
            self.mac.post(self.mac.mouse_event(kind, px, py, button))
            self.last = (px, py)
            time.sleep(self.glide_s / steps)

    def move(self, x: float, y: float) -> None:
        self.busy = True
        try:
            self._glide(x, y, self.mac.MOUSE_MOVED)
        finally:
            self.busy = False

    def click(self, x: float, y: float, button: str = "left", count: int = 1) -> None:
        m = self.mac
        down, up, btn = ((m.RIGHT_DOWN, m.RIGHT_UP, m.BUTTON_RIGHT) if button == "right"
                         else (m.LEFT_DOWN, m.LEFT_UP, m.BUTTON_LEFT))
        self.busy = True
        try:
            self._glide(x, y, m.MOUSE_MOVED)
            for n in range(1, count + 1):
                m.post(m.mouse_event(down, x, y, btn, clicks=n))
                time.sleep(0.02)
                m.post(m.mouse_event(up, x, y, btn, clicks=n))
                time.sleep(0.06)
            self.last = (x, y)
        finally:
            self.busy = False

    def drag(self, x: float, y: float, to_x: float, to_y: float) -> None:
        m = self.mac
        self.busy = True
        try:
            self._glide(x, y, m.MOUSE_MOVED)
            m.post(m.mouse_event(m.LEFT_DOWN, x, y, m.BUTTON_LEFT, clicks=1))
            time.sleep(0.08)
            self._glide(to_x, to_y, m.LEFT_DRAGGED)
            time.sleep(0.05)
            m.post(m.mouse_event(m.LEFT_UP, to_x, to_y, m.BUTTON_LEFT, clicks=1))
            self.last = (to_x, to_y)
        finally:
            self.busy = False

    def scroll(self, x: float, y: float, dy: int, dx: int = 0) -> None:
        """dy > 0 scrolls up, dy < 0 scrolls down (in lines)."""
        self.move(x, y)
        step = 1 if dy >= 0 else -1
        for _ in range(abs(dy)):
            self.mac.post(self.mac.scroll_event(step, 0))
            time.sleep(0.015)
        hstep = 1 if dx >= 0 else -1
        for _ in range(abs(dx)):
            self.mac.post(self.mac.scroll_event(0, hstep))
            time.sleep(0.015)

    def type_text(self, text: str) -> None:
        m = self.mac
        for ch in text:
            if ch == "\n":
                self._tap(KEYCODES["return"])
            elif ch == "\t":
                self._tap(KEYCODES["tab"])
            else:
                m.post(m.key_event(0, True, 0, ch))
                m.post(m.key_event(0, False, 0, ch))
            time.sleep(0.008)

    def _tap(self, code: int, flags: int = 0) -> None:
        self.mac.post(self.mac.key_event(code, True, flags))
        time.sleep(0.01)
        self.mac.post(self.mac.key_event(code, False, flags))

    def press(self, combo: str) -> None:
        mods, key = parse_keys(combo)
        flags = 0
        for name in mods:
            flags |= MODIFIERS[name]
        self._tap(KEYCODES[key], flags)


class RecordingHands:
    """Records what would have happened. Used for dry runs and tests."""

    def __init__(self, start: tuple[float, float] = (0.0, 0.0)) -> None:
        self.calls: list[tuple] = []
        self.busy = False
        self.last = start
        self._pos = start

    def ready(self) -> str | None:
        return None

    def position(self) -> tuple[float, float]:
        return self._pos

    def move(self, x, y):
        self.calls.append(("move", x, y))
        self.last = self._pos = (x, y)

    def click(self, x, y, button="left", count=1):
        self.calls.append(("click", x, y, button, count))
        self.last = self._pos = (x, y)

    def drag(self, x, y, to_x, to_y):
        self.calls.append(("drag", x, y, to_x, to_y))
        self.last = self._pos = (to_x, to_y)

    def scroll(self, x, y, dy, dx=0):
        self.calls.append(("scroll", x, y, dy, dx))
        self.last = self._pos = (x, y)

    def type_text(self, text):
        self.calls.append(("type", text))

    def press(self, combo):
        parse_keys(combo)
        self.calls.append(("keys", combo))


def create_hands(mouse_speed: str = "fast"):
    import platform

    if platform.system() == "Darwin":
        return MacHands(mouse_speed)
    raise RuntimeError("Clicking and typing work on macOS for now; Windows and Linux are planned.")
