"""Stop her at once: Esc pressed twice within a second, or you moving the mouse.

While a task runs, a thread checks every 30 ms:
- Esc down-presses, always (needs Input Monitoring for the terminal app;
  without it this check is skipped and Ctrl+C and the mouse still work);
- the pointer, while she is acting (`armed`): when FRIDAY isn't moving it
  and it is more than `tolerance` points from where she left it on two
  checks in a row (one odd reading is not you), you took over.
Either one sets `stop` (a threading.Event the agent checks between actions)
and records why, plus where the pointer went in `detail`. While she is only
thinking the agent disarms the pointer check and instead looks again if the
pointer moved (see agent.py).
"""

from __future__ import annotations

import math
import threading
import time
from typing import Callable


class Watchdog:
    def __init__(self, stop: threading.Event, hands, esc_down: Callable[[], bool] | None = None,
                 tolerance: float = 24.0, interval: float = 0.03, double_press_s: float = 1.0) -> None:
        self.stop = stop
        self.hands = hands
        self.esc_down = esc_down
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
                    self.trigger("you pressed Esc twice")
                self._last_esc = now
            self._esc_was_down = down
        if self.armed and not self.hands.busy:
            x, y = self.hands.position()
            lx, ly = self.hands.last
            moved = math.hypot(x - lx, y - ly)
            self._away = self._away + 1 if moved > self.tolerance else 0
            if self._away >= 2:
                self.detail = f"the pointer moved {moved:.0f} points, from {lx:.0f},{ly:.0f} to {x:.0f},{y:.0f}"
                self.trigger("you moved the mouse")

    def _run(self) -> None:
        while not self._quit.is_set() and not self.stop.is_set():
            try:
                self.check_once()
            except Exception:  # a failing check must never crash the task
                pass
            self._quit.wait(self.interval)
