"""Mouse and keyboard. Everything takes screen points.

MacHands posts CoreGraphics events (needs Accessibility for the terminal app).
With `pointer = "keep"` (the default) a click on a button, link, menu item or
one-line text field is done through Accessibility (screen/ax.py), and your
pointer stays where you left it; anything else gets a real click. The pointer
glides to each real click, quickly by default or slowly enough to follow
(`mouse_speed = "slow"`). Text is typed as Unicode, so it doesn't
depend on the keyboard layout. RecordingHands does nothing but remember the
calls, for dry runs and tests.
"""

from __future__ import annotations

import os

import math
import time

# US layout virtual key codes (HIToolbox Events.h)
# Typing into web pages: Safari and Chrome handle keys in another process, a little behind. Too fast and
# letters drop, or the last one lands after her next click has moved to another field ("Asa Pati").
KEY_HOLD_S = 0.004  # between a letter's key down and key up
KEY_GAP_S = 0.012  # between letters
TYPE_SETTLE_S = 0.15  # after the last letter, before her next action
FOCUS_SETTLE_S = 0.25  # after putting the cursor in a field through Accessibility, before typing
PRESS_SETTLE_S = 0.15  # after pressing something through Accessibility, before her next action
MENU_SETTLE_S = 0.4  # after choosing from a menu: a web page applies the choice a moment later ("Pune" → Mumbai sent)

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


# Shortcuts macOS itself answers, not the app in front: they can't be sent to one app.
_SYSTEM_KEYS = {
    frozenset({"cmd"}): {"tab", "space", "`"},
    frozenset({"cmd", "shift"}): {"tab", "3", "4", "5", "`"},
    frozenset({"cmd", "alt"}): {"escape", "space"},
    frozenset({"ctrl"}): {"left", "right", "up", "down", "space"},
    frozenset(): {"f3", "f4", "f11"},
}


def system_shortcut(combo: str) -> bool:
    """cmd+tab, cmd+space, ctrl+left and the like: answered by macOS, not by an app."""
    mods, key = parse_keys(combo)
    key = {"esc": "escape"}.get(key, key)
    return key in _SYSTEM_KEYS.get(mods, ())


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
    def __init__(self, mouse_speed: str = "fast", pointer: str = "keep") -> None:
        from . import macos

        self.mac = macos
        self.glide_s = 0.6 if mouse_speed == "slow" else 0.12
        self.keep_pointer = pointer != "move"
        self.busy = False  # True while FRIDAY is moving the pointer
        self.last: tuple[float, float] = macos.cursor()
        self._ax = None
        self._ax_failed = False
        # Her bar, when you type to her while she works: .in_bar() says it has your keyboard, so her keys
        # go straight to the app she works in; .take_back() after her clicks; .give_back() for a shortcut
        # only macOS answers. None: her keys go wherever the keyboard is, as yours do.
        self.keyboard = None
        self.keyed_at = float("-inf")  # when she last sent a key (time.monotonic)

    def ax(self):
        """Accessibility, once it's allowed (None before that, or off a Mac)."""
        if self._ax is None and not self._ax_failed:
            try:
                from .ax import MacAX

                self._ax = MacAX()
            except Exception:  # no PyObjC ApplicationServices: plain clicks it is
                self._ax_failed = True
        return self._ax if self._ax is not None and self._ax.trusted() else None

    def target_at(self, x: float, y: float):
        """What a click at (x, y) would hit: an ax.Element with its real label, or None."""
        ax = self.ax()
        if ax is None:
            return None
        from .ax import find_target

        try:
            return find_target(ax, x, y, os.getpid())
        except Exception:  # an app that doesn't answer: click it the ordinary way
            return None

    def focused_field(self):
        """The field her typing would go into (an ax.Element with its label and whether it's a password
        field), or None when Accessibility can't tell."""
        ax = self.ax()
        if ax is None:
            return None
        try:
            return ax.focused()
        except Exception:  # an app that doesn't answer: the text checks still apply
            return None

    def ready(self) -> str | None:
        if not self.mac.can_control():
            who = "FRIDAY" if os.environ.get("FRIDAY_APP_BUNDLE") == "1" else "your terminal app"
            return ("I need Accessibility permission to click and type: System Settings > Privacy & Security > "
                    f"Accessibility, turn on {who}, then restart it.")
        return None

    def position(self) -> tuple[float, float]:
        return self.mac.cursor()

    def front_app(self) -> str:
        """The app in front, where keys and typing go ("" if unknown)."""
        return self.mac.front_app()

    def host_app(self) -> str:
        """The app `friday` was started from, such as the terminal ("" if none)."""
        return self.mac.host_app()

    # ---- her keys, while you type to her ---------------------------------------------------

    def idle_s(self) -> float:
        """How long since you last used the mouse or keyboard."""
        return self.mac.seconds_since()

    def keys_idle_s(self) -> float | None:
        """How long since a key was last pressed in another app (None while your keyboard is in her bar, where
        typing to her is not taking over)."""
        if self._bar_has_keys():
            return None
        return self.mac.seconds_since(self.mac.EVENT_KEY_DOWN)

    def _bar_has_keys(self) -> bool:
        kb = self.keyboard
        try:
            return kb is not None and bool(kb.in_bar())
        except Exception:
            return False

    def _her_app(self) -> int | None:
        """Where her keys go: the app in front, when your keyboard is in her bar. None: the usual way."""
        if not self._bar_has_keys():
            return None
        try:
            pid = self.mac.front_pid()
        except Exception:
            return None
        return pid if pid and pid != os.getpid() else None

    def _send(self, event, pid: int | None) -> None:
        self.keyed_at = time.monotonic()  # her own key: the watchdog must not take it for yours
        if pid:
            self.mac.post_to(pid, event)
        else:
            self.mac.post(event)

    def keys_back(self) -> None:
        """After she opened an app: if you were typing to her, your keyboard stays in her bar."""
        self._keep_keys(self._bar_has_keys())

    def _keep_keys(self, had: bool) -> None:
        """After her real click or drag: your keyboard goes back to her bar, where you were typing."""
        if had and self.keyboard is not None:
            try:
                self.keyboard.take_back()
            except Exception:
                pass

    # ---- the pointer ---------------------------------------------------------------------------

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

    def click(self, x: float, y: float, button: str = "left", count: int = 1, target=None) -> str:
        """Returns how: "pressed" or "focused" (through Accessibility, the pointer didn't move) or "clicked"."""
        if self.keep_pointer and target is not None and button == "left" and count == 1:
            ax = self.ax()
            try:
                if ax is not None and target.pressable and ax.press(target):
                    time.sleep(MENU_SETTLE_S if target.role == "AXMenuItem" else PRESS_SETTLE_S)
                    return "pressed"
                if ax is not None and target.focusable and ax.focus(target):
                    time.sleep(FOCUS_SETTLE_S)  # a web page moves its cursor a moment later than Accessibility says
                    return "focused"
            except Exception:  # fall back to a real click
                pass
        m = self.mac
        down, up, btn = ((m.RIGHT_DOWN, m.RIGHT_UP, m.BUTTON_RIGHT) if button == "right"
                         else (m.LEFT_DOWN, m.LEFT_UP, m.BUTTON_LEFT))
        had = self._bar_has_keys()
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
            self._keep_keys(had)
        return "clicked"

    def drag(self, x: float, y: float, to_x: float, to_y: float) -> None:
        m = self.mac
        had = self._bar_has_keys()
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
            self._keep_keys(had)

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
        """Letter by letter, at a pace web pages keep up with; returns once the last letter has had time to
        land, so her next click (often into the next field) can't overtake it."""
        m = self.mac
        pid = self._her_app()
        for ch in text:
            if ch == "\n":
                self._tap(KEYCODES["return"], pid=pid)
            elif ch == "\t":
                self._tap(KEYCODES["tab"], pid=pid)
            else:
                self._send(m.key_event(0, True, 0, ch), pid)
                time.sleep(KEY_HOLD_S)
                self._send(m.key_event(0, False, 0, ch), pid)
            time.sleep(KEY_GAP_S)
        time.sleep(TYPE_SETTLE_S)

    def _tap(self, code: int, flags: int = 0, pid: int | None = None) -> None:
        self._send(self.mac.key_event(code, True, flags), pid)
        time.sleep(0.01)
        self._send(self.mac.key_event(code, False, flags), pid)

    def press(self, combo: str) -> None:
        mods, key = parse_keys(combo)
        flags = 0
        for name in mods:
            flags |= MODIFIERS[name]
        if system_shortcut(combo) and self._bar_has_keys() and self.keyboard is not None:
            try:
                self.keyboard.give_back()  # only macOS answers this one: the keyboard goes back to your app
            except Exception:
                pass
        self._tap(KEYCODES[key], flags, pid=self._her_app())


class RecordingHands:
    """Records what would have happened. Used for dry runs and tests."""

    def __init__(self, start: tuple[float, float] = (0.0, 0.0)) -> None:
        self.calls: list[tuple] = []
        self.busy = False
        self.last = start
        self._pos = start
        self.front = ""  # the app in front; "" means unknown, as on Linux
        self.host = ""  # the app she was started from
        self.targets: dict[tuple[float, float], object] = {}  # what is under a point, for tests
        self.keep_pointer = True
        self.keyboard = None
        self.focused = None  # the field typing goes into: set by a click on a field, or by a test

    def ready(self) -> str | None:
        return None

    def position(self) -> tuple[float, float]:
        return self._pos

    def front_app(self) -> str:
        return self.front

    def host_app(self) -> str:
        return self.host

    def move(self, x, y):
        self.calls.append(("move", x, y))
        self.last = self._pos = (x, y)

    def target_at(self, x, y):
        return self.targets.get((round(x), round(y)))

    def focused_field(self):
        return self.focused

    def click(self, x, y, button="left", count=1, target=None):
        if target is not None and getattr(target, "role", "") in {"AXTextField", "AXComboBox", "AXTextArea"}:
            self.focused = target  # clicking a field puts the cursor there
        if self.keep_pointer and target is not None and button == "left" and count == 1:
            if target.pressable:
                self.calls.append(("press", target.title))
                return "pressed"
            if target.focusable:
                self.calls.append(("focus", target.title))
                return "focused"
        self.calls.append(("click", x, y, button, count))
        self.last = self._pos = (x, y)
        return "clicked"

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


def create_hands(mouse_speed: str = "fast", pointer: str = "keep"):
    import platform

    if platform.system() == "Darwin":
        return MacHands(mouse_speed, pointer)
    raise RuntimeError("Clicking and typing work on macOS for now; Windows and Linux are planned.")
