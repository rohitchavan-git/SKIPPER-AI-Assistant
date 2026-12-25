"""The routines clock (#25): what to do each tick, kept apart from AppKit so it can be tested."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from ..routines import LATE_MIN, PAUSE_AFTER


class RoutineClock:
    def __init__(self, routines, busy: Callable[[], bool], run: Callable[[str], object],
                 ask: Callable[[object, Callable[[], None], Callable[[], None]], None],
                 log: Callable[[str], None] = lambda line: None, now: Callable[[], datetime] = datetime.now) -> None:
        self.routines, self.busy, self.run, self.ask, self.log, self.now = routines, busy, run, ask, log, now
        self.asking = None  # the routine whose question is up, and since when
        self.asked_at: datetime | None = None

    def tick(self) -> str:
        """One check. Returns the id of the routine it started or asked about, or ""."""
        if self.asking is not None:
            if self.asked_at and (self.now() - self.asked_at).total_seconds() > LATE_MIN * 60:
                self._pass(self.asking)  # nobody answered: that's a "not now" too
            return ""
        if self.busy():
            return ""  # he's working: the routine waits (up to its half hour)
        due = self.routines.due(self.now())
        if not due:
            return ""
        r = due[0]
        if r.ask:
            self.asking, self.asked_at = r, self.now()
            self.ask(r, lambda: self._go(r), lambda: self._pass(r))
            return r.id
        self._go(r)
        return r.id

    def app_opened(self, app: str) -> str:
        """An app just opened: start (or ask about) the first routine waiting for it. Its id, or ""."""
        if self.asking is not None or self.busy():
            return ""  # another question is up, or he's working: it waits for the next time the app opens
        waiting = self.routines.opened(app, self.now())
        if not waiting:
            return ""
        r = waiting[0]
        if r.ask:
            self.asking, self.asked_at = r, self.now()
            self.ask(r, lambda: self._go(r), lambda: self._pass(r))
        else:
            self._go(r)
        return r.id

    def _go(self, r) -> None:
        self.asking = self.asked_at = None
        self.routines.ran(r.id, self.now())
        self.log(f"routine: {r.describe()}")
        self.run(r.request)

    def _pass(self, r) -> None:
        self.asking = self.asked_at = None
        if self.routines.not_now(r.id, self.now()):
            self.log(f"routine paused after {PAUSE_AFTER} \u201cnot now\u201ds in a row: {r.describe()}")
