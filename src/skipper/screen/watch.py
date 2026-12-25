"""Stop him at once: Esc pressed twice within a second, or you taking over (moving the mouse, or
typing in another app).

Esc twice, two ways:
- in SKIPPER.app, Esc is a hotkey he holds only while he acts (`esc_key`, app/hotkey.py EscKey).
  A hotkey needs no permission at all. While he holds it, your Esc goes to him, not to the app in
  front, and his own Esc goes straight to that app (hands.py). He lets go of it while he waits for
  you to finish after you took over, so your Esc works in your apps again;
- otherwise (in a terminal, or while he waits for you) a thread polls the key, which needs Input
  Monitoring; without it this check is skipped, and Stop, "stop" and Ctrl+C still work.

While a task runs, the same thread checks every 30 ms:
- the pointer, while he is acting (`armed`): when SKIPPER isn't moving it
  and it is more than `tolerance` points from where he left it on two
  checks in a row (one odd reading is not you), you took over.
- keys you press in another app, while he is acting (`keys_idle`: seconds since
  the last key press, or None while your keyboard is in his bar); his own keys
  don't count (`hands.keyed_at`).
Any of them sets `stop` (a threading.Event the agent checks between actions)
and records why, plus where the pointer went in `detail`. On a takeover the
agent can wait for you to finish and carry on (Settings > When you take over).
While he is only thinking the agent disarms the pointer check and instead
looks again if the pointer moved (see agent.py).
"""

from __future__ import annotations

import math
import threading
import time
from typing import Callable


MOVED, TYPED, ESC_TWICE = "you moved the mouse", "you typed", "you pressed Esc twice"
TAKEOVERS = (MOVED, TYPED)  # you took over: he may wait for you and carry on
OWN_KEY_S = 0.3  # a key press this soon after one of his is his
ESC_GRACE_S = 0.25  # while he holds Esc, a key press is typing only if no Esc arrived with it

# SKIPPER.app's Esc hotkey (app/hotkey.py EscKey), set when the app starts; None in a terminal.
esc_hotkey = None


def use_esc_hotkey(key) -> None:
    global esc_hotkey
    esc_hotkey = key


on_esc = None  # SKIPPER.app: every Esc press while he holds it also goes here (the controller: No while he asks)


def when_esc(fn) -> None:
    global on_esc
    on_esc = fn


def esc_hotkey_active() -> bool:
    """Is SKIPPER holding Esc right now (so Esc goes to him, not to the app in front)?"""
    return bool(esc_hotkey is not None and getattr(esc_hotkey, "active", False))


class Watchdog:
    def __init__(self, stop: threading.Event, hands, esc_down: Callable[[], bool] | None = None,
                 tolerance: float = 24.0, interval: float = 0.03, double_press_s: float = 1.0,
                 keys_idle: Callable[[], float | None] | None = None, esc_key=None) -> None:
        self.stop = stop
        self.hands = hands
        self.esc_down = esc_down
        self.esc_key = esc_key  # watch(on_press) / unwatch() / active: Esc as a hotkey (no permission)
        self.keys_idle = keys_idle
        self.tolerance = tolerance
        self.interval = interval
        self.double_press_s = double_press_s
        self.reason = ""
        self.detail = ""  # for the log: how far the pointer went, and where
        self.armed = True  # watch the pointer; the agent turns this off while he thinks
        self._away = 0  # checks in a row with the pointer away from where he left it
        self._quit = threading.Event()
        self._thread: threading.Thread | None = None
        self._esc_was_down = False
        self._last_esc = float("-inf")
        self._esc_key_on = False  # between start() and close(), when there is an esc_key
        self._key_pending: float | None = None  # when a key you may have typed went down (see ESC_GRACE_S)

    def __enter__(self) -> "Watchdog":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def start(self) -> None:
        """Start watching (again, after a takeover he waited out)."""
        self._quit.clear()
        self.reason = self.detail = ""
        self._away = 0
        self._key_pending = None
        self.hands.last = self.hands.position()
        if self.esc_key is not None and not self._esc_key_on:
            self.esc_key.watch(self.esc_pressed)
            self._esc_key_on = True
        self._thread = threading.Thread(target=self._run, name="skipper-watchdog", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._quit.set()
        if self._esc_key_on:
            self._esc_key_on = False
            try:
                self.esc_key.unwatch()  # your Esc goes back to your apps
            except Exception:
                pass
        if self._thread:
            self._thread.join(timeout=1)

    def _holding_esc(self) -> bool:
        return self._esc_key_on and bool(getattr(self.esc_key, "active", False))

    def arm(self) -> None:
        """Watch the pointer from where it is now."""
        self.hands.last = self.hands.position()
        self._away = 0
        self._key_pending = None
        self.armed = True

    def disarm(self) -> None:
        self.armed = False
        self._away = 0

    def trigger(self, reason: str) -> None:
        if not self.stop.is_set():
            self.reason = reason
            self.stop.set()

    def esc_pressed(self, now: float | None = None) -> None:
        """Esc went down: from the hotkey (on the main thread) or from the poll below. Two within
        double_press_s stop him. His own Esc presses don't count."""
        now = time.monotonic() if now is None else now
        if now - getattr(self.hands, "keyed_at", float("-inf")) <= OWN_KEY_S:
            return
        if on_esc is not None:  # one Esc while he asks you something is No
            try:
                on_esc()
            except Exception:  # answering must never break stopping
                pass
        self._last_esc, last = now, self._last_esc
        if now - last <= self.double_press_s:
            self.trigger(ESC_TWICE)

    def check_once(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        if self.esc_down is not None and not self._holding_esc():  # the hotkey counts presses itself
            down = bool(self.esc_down())
            if down and not self._esc_was_down:
                self.esc_pressed(now)
            self._esc_was_down = down
        if self.armed and not self.hands.busy:
            x, y = self.hands.position()
            lx, ly = self.hands.last
            moved = math.hypot(x - lx, y - ly)
            self._away = self._away + 1 if moved > self.tolerance else 0
            if self._away >= 2:
                self.detail = f"the pointer moved {moved:.0f} points, from {lx:.0f},{ly:.0f} to {x:.0f},{y:.0f}"
                self.trigger(MOVED)
        if self.armed and self.keys_idle is not None and not self.stop.is_set():
            idle = self.keys_idle()
            if idle is not None and idle < self.interval * 4:
                his = getattr(self.hands, "keyed_at", float("-inf"))
                if now - his > idle + OWN_KEY_S:  # pressed well after his last key: yours
                    if not self._holding_esc():
                        self._typed()
                    elif self._key_pending is None:
                        self._key_pending = now - idle  # Esc or typing? The hotkey tells, a moment later
            if self._key_pending is not None and now - self._key_pending >= ESC_GRACE_S:
                was_esc = self._last_esc >= self._key_pending - self.interval
                self._key_pending = None
                if not was_esc:
                    self._typed()

    def _typed(self) -> None:
        self.detail = "you pressed a key in another app"
        self.trigger(TYPED)

    def _run(self) -> None:
        while not self._quit.is_set() and not self.stop.is_set():
            try:
                self.check_once()
            except Exception:  # a failing check must never crash the task
                pass
            self._quit.wait(self.interval)
