"""Stop her at once: Esc pressed twice within a second, or you taking over (moving the mouse, or
typing in another app).

While a task runs, a thread checks every 30 ms:
- Esc down-presses, always (needs Input Monitoring for the terminal app;
  without it this check is skipped and Ctrl+C and the mouse still work);
- the pointer, while she is acting (`armed`): when FRIDAY isn't moving it
  and it is more than `tolerance` points from where she left it on two
  checks in a row (one odd reading is not you), you took over.
- keys you press in another app, while she is acting (`keys_idle`: seconds since
  the last key press, or None while your keyboard is in her bar); her own keys
  don't count (`hands.keyed_at`).
Any of them sets `stop` (a threading.Event the agent checks between actions)
and records why, plus where the pointer went in `detail`. On a takeover the
agent can wait for you to finish and carry on (Settings > When you take over).
While she is only thinking the agent disarms the pointer check and instead
looks again if the pointer moved (see agent.py).
"""

from __future__ import annotations

import math
import threading
import time
from typing import Callable


MOVED, TYPED, ESC_TWICE = "you moved the mouse", "you typed", "you pressed Esc twice"
TAKEOVERS = (MOVED, TYPED)  # you took over: she may wait for you and carry on
OWN_KEY_S = 0.3  # a key press this soon after one of hers is hers


class Watchdog:
    def __init__(self, stop: threading.Event, hands, esc_down: Callable[[], bool] | None = None,
                 tolerance: float = 24.0, interval: float = 0.03, double_press_s: float = 1.0,
                 keys_idle: Callable[[], float | None] | None = None) -> None:
        self.stop = stop
        self.hands = hands
        self.esc_down = esc_down
        self.keys_idle = keys_idle
        self.tolerance = tolerance
        self.interval = interval
        self.double_press_s = double_press_s
        self.reason = ""
        self.detail = ""  # for the log: how far the pointer went, and where
        self.armed = True  # watch the pointer; the agent turns this off while she thinks
        self._away = 0  # checks in a row with the pointer away from where she left it
        self._quit = threading.Event()
        self._thread: threading.Thread | None = None
        self._esc_was_down = False
        self._last_esc = float("-inf")

    def __enter__(self) -> "Watchdog":
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def start(self) -> None:
        """Start watching (again, after a takeover she waited out)."""
        self._quit.clear()
        self.reason = self.detail = ""
        self._away = 0
        self.hands.last = self.hands.position()
        self._thread = threading.Thread(target=self._run, name="friday-watchdog", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._quit.set()
        if self._thread:
            self._thread.join(timeout=1)

    def arm(self) -> None:
        """Watch the pointer from where it is now."""
        self.hands.last = self.hands.position()
        self._away = 0
        self.armed = True

    def disarm(self) -> None:
        self.armed = False
        self._away = 0

    def trigger(self, reason: str) -> None:
        if not self.stop.is_set():
            self.reason = reason
            self.stop.set()

    def check_once(self, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        if self.esc_down is not None:
            down = bool(self.esc_down())
            if down and not self._esc_was_down:
                if now - self._last_esc <= self.double_press_s:
                    self.trigger(ESC_TWICE)
                self._last_esc = now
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
                hers = getattr(self.hands, "keyed_at", float("-inf"))
                if now - hers > idle + OWN_KEY_S:  # pressed well after her last key: yours
                    self.detail = "you pressed a key in another app"
                    self.trigger(TYPED)

    def _run(self) -> None:
        while not self._quit.is_set() and not self.stop.is_set():
            try:
                self.check_once()
            except Exception:  # a failing check must never crash the task
                pass
            self._quit.wait(self.interval)
