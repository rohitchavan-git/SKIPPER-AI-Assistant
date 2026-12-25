"""The routines clock (#25): what to do each tick, kept apart from AppKit so it can be tested."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from ..routines import LATE_MIN, PAUSE_AFTER, folder_files, with_files


class RoutineClock:
    def __init__(self, routines, busy: Callable[[], bool], run: Callable[[str], object],
                 ask: Callable[[object, Callable[[], None], Callable[[], None]], None],
                 log: Callable[[str], None] = lambda line: None, now: Callable[[], datetime] = datetime.now,
                 files: Callable[[str], set[str]] = folder_files) -> None:
        self.routines, self.busy, self.run, self.ask, self.log, self.now = routines, busy, run, ask, log, now
        self.files = files
        self.seen: dict[str, set[str]] = {}  # each watched folder's files at the last look
        self.settle: set[str] = set()  # folder routines that just ran: their own changes aren't new files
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
            return self._new_files()
        r = due[0]
        if r.ask:
            self.asking, self.asked_at = r, self.now()
            self.ask(r, lambda: self._go(r), lambda: self._pass(r))
            return r.id
        self._go(r)
        return r.id

    def _new_files(self) -> str:
        """A file landed in a watched folder: run (or ask about) its routine, with the new files. The first look
        at a folder only notes what's there already."""
        for r in self.routines.watched():
            now_there = self.files(r.folder)
            before = self.seen.get(r.id)
            self.seen[r.id] = now_there
            if r.id in self.settle:  # it just ran: what it renamed or made there mustn't start it again
                self.settle.discard(r.id)
                continue
            new = sorted(now_there - before) if before is not None else []
            if not new:
                continue
            request = with_files(r.request, r.folder, new)
            if r.ask:
                self.asking, self.asked_at = r, self.now()
                self.ask(r, lambda: self._go(r, request), lambda: self._pass(r))
            else:
                self._go(r, request)
            return r.id
        return ""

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

    def _go(self, r, request: str = "") -> None:
        self.asking = self.asked_at = None
        if r.folder:
            self.settle.add(r.id)
        self.routines.ran(r.id, self.now())
        self.log(f"routine: {r.describe()}")
        self.run(request or r.request)

    def _pass(self, r) -> None:
        self.asking = self.asked_at = None
        if self.routines.not_now(r.id, self.now()):
            self.log(f"routine paused after {PAUSE_AFTER} \u201cnot now\u201ds in a row: {r.describe()}")
