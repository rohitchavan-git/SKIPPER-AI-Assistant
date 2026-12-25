"""Routines (#25), and the morning brief they make possible (#17): a request he runs on his own at a time you
choose, on the days you choose, asking first if you want. Kept in ~/.skipper/routines.json, on this Mac.

A routine can also start when an app opens ("when Zoom opens, turn on Do Not Disturb"), at most once a day.

A routine you keep saying "Not now" to pauses itself after three times in a row; a routine missed by more than
half an hour (the Mac was asleep) waits for its next day rather than running late.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

MAX_ROUTINES = 50
LATE_MIN = 30  # run up to this many minutes after its time, never later
PAUSE_AFTER = 3  # "Not now" this many times in a row: it pauses itself
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DAY_WORDS = {"daily": "daily", "every day": "daily", "everyday": "daily", "roz": "daily", "रोज़": "daily",
              "रोज": "daily", "weekdays": "weekdays", "weekday": "weekdays", "weekends": "weekends",
              "weekend": "weekends"}
_TIME = re.compile(r"^(\d{1,2}):(\d{2})$")


class RoutineError(ValueError):
    """Short enough to say out loud."""


@dataclass
class Routine:
    id: str
    at: str  # "08:00"
    days: str  # "daily", "weekdays", "weekends" or "mon,wed,fri"
    request: str
    ask: bool = False
    last: str = ""  # the day it last ran or was passed, YYYY-MM-DD
    skipped: int = 0  # "Not now" in a row
    paused: bool = False
    app: str = ""  # set: it runs when this app opens (once a day), not at a time

    def describe(self) -> str:
        state = " (paused)" if self.paused else " (asks first)" if self.ask else ""
        if self.app:
            return f"when {self.app} opens: {self.request}{state}"
        days = {"daily": "every day", "weekdays": "on weekdays", "weekends": "at weekends"}.get(
            self.days, "on " + ", ".join(d.title() for d in self.days.split(",")))
        return f"{self.at} {days}: {self.request}{state}"


def clean_days(text: str) -> str:
    low = " ".join((text or "daily").lower().replace("&", ",").split())
    if low in _DAY_WORDS:
        return _DAY_WORDS[low]
    picked = [d for d in DAYS if re.search(rf"\b{d}", low)]
    if not picked:
        raise RoutineError("say which days: daily, weekdays, weekends, or days like mon,wed,fri")
    return ",".join(picked)


def clean_time(text: str) -> str:
    m = _TIME.match((text or "").strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise RoutineError("give the time as 24-hour HH:MM, like 08:00 or 18:30")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def on_day(days: str, when: datetime) -> bool:
    day = DAYS[when.weekday()]
    if days == "daily":
        return True
    if days == "weekdays":
        return day not in {"sat", "sun"}
    if days == "weekends":
        return day in {"sat", "sun"}
    return day in days.split(",")


class Routines:
    def __init__(self, home: Path) -> None:
        self.path = Path(home) / "routines.json"

    def all(self) -> list[Routine]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out = []
        for item in data.get("routines", []):
            try:
                out.append(Routine(**{k: item[k] for k in Routine.__dataclass_fields__ if k in item}))
            except TypeError:
                continue
        return out

    def _save(self, routines: list[Routine]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"routines": [asdict(r) for r in routines]}, indent=2, ensure_ascii=False),
                       encoding="utf-8")
        tmp.replace(self.path)

    def add(self, at: str, days: str, request: str, ask: bool = False, app: str = "") -> Routine:
        """At a time on some days; or, with `app`, when that app opens (at and days are then left out)."""
        request = " ".join((request or "").split())[:300]
        if not request:
            raise RoutineError("a routine needs something to do")
        routines = self.all()
        if len(routines) >= MAX_ROUTINES:
            raise RoutineError(f"you have {MAX_ROUTINES} routines already: remove one first")
        app = " ".join((app or "").split())[:60]
        if app:
            r = Routine(uuid.uuid4().hex[:8], "", "daily", request, ask, app=app)
        else:
            r = Routine(uuid.uuid4().hex[:8], clean_time(at), clean_days(days), request, ask)
        self._save(routines + [r])
        return r

    def find(self, key: str) -> Routine | None:
        """By id, by number in the list (1 is the first), or by words in its request."""
        routines = self.all()
        key = (key or "").strip()
        if key.isdigit() and 1 <= int(key) <= len(routines):
            return routines[int(key) - 1]
        return next((r for r in routines if r.id == key), None) or next(
            (r for r in routines if key and key.lower() in r.request.lower()), None)

    def remove(self, key: str) -> Routine | None:
        r = self.find(key)
        if r is not None:
            self._save([x for x in self.all() if x.id != r.id])
        return r

    def _update(self, rid: str, **changes) -> Routine | None:
        routines = self.all()
        for r in routines:
            if r.id == rid:
                for k, v in changes.items():
                    setattr(r, k, v)
                self._save(routines)
                return r
        return None

    def due(self, now: datetime) -> list[Routine]:
        """The routines to run now: their day, at or up to LATE_MIN minutes after their time, not yet today."""
        today, minutes = now.strftime("%Y-%m-%d"), now.hour * 60 + now.minute
        out = []
        for r in self.all():
            if r.app or not r.at:
                continue  # those start when their app opens (opened)
            h, m = (int(x) for x in r.at.split(":"))
            late = minutes - (h * 60 + m)
            if not r.paused and r.last != today and on_day(r.days, now) and 0 <= late <= LATE_MIN:
                out.append(r)
        return out

    def opened(self, app: str, now: datetime) -> list[Routine]:
        """The routines to run because `app` just opened: not paused, not already today."""
        name, today = (app or "").strip().lower(), now.strftime("%Y-%m-%d")
        return [r for r in self.all() if r.app and r.app.lower() == name and not r.paused and r.last != today]

    def ran(self, rid: str, now: datetime) -> None:
        self._update(rid, last=now.strftime("%Y-%m-%d"), skipped=0)

    def not_now(self, rid: str, now: datetime) -> bool:
        """You passed it today. True when that paused it (PAUSE_AFTER in a row)."""
        r = self.find(rid)
        if r is None:
            return False
        skipped = r.skipped + 1
        self._update(rid, last=now.strftime("%Y-%m-%d"), skipped=skipped, paused=skipped >= PAUSE_AFTER)
        return skipped >= PAUSE_AFTER

    def resume(self, key: str) -> Routine | None:
        r = self.find(key)
        return self._update(r.id, paused=False, skipped=0) if r is not None else None


_ON_APP = re.compile(r"^when (.+?) (?:opens|open|starts|launches)(?: (ask(?:-?first)?))?$", re.I)


def split_routine(arg: str) -> tuple[str, str, str, bool, str]:
    """"08:00 weekdays ask | brief me" -> ("08:00", "weekdays", "brief me", True, ""). Days default to daily.
    "when Zoom opens | turn on Do Not Disturb" -> ("", "daily", "turn on Do Not Disturb", False, "Zoom")."""
    head, _, request = arg.partition("|")
    words = head.split()
    if not words or not request.strip():
        raise RoutineError("a routine needs a time and a request, like 08:00 weekdays | brief me")
    on_app = _ON_APP.match(" ".join(words))
    if on_app:
        return "", "daily", request.strip(), bool(on_app.group(2)), on_app.group(1).strip()
    ask = any(w.lower() in {"ask", "ask-first", "askfirst"} for w in words)
    days = " ".join(w for w in words[1:] if w.lower() not in {"ask", "ask-first", "askfirst"}) or "daily"
    return clean_time(words[0]), clean_days(days), request.strip(), ask, ""
