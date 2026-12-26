"""The Activity view (plan #11): what he's doing now, what's coming up, and what he has finished today, each with
a way to stop it (Stop, Cancel, Pause) or take it back (Undo).

    now        the request running now, and one waiting behind it
    coming up  what he prepares in the background or has ready, timers that haven't gone off, and
               routines (a time, an app opening, a file landing in a folder)
    finished   today's tasks, newest first, with their steps (journal.py)

Only the deciding is here; app/ui.py draws it, and `skipper activity` prints it. Nothing in it leaves your computer.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .journal import Journal, Row, rows
from .routines import LATE_MIN, Routine, Routines, on_day

RESULTS = {"done": "Done", "ready for you": "Ready for you to check", "stopped": "Stopped", "asked": "Stopped",
           "declined": "You said no", "dry run": "Dry run"}
NOT_FINISHED = "Not finished"


@dataclass(frozen=True)
class Now:
    text: str
    by: str = ""  # "" for you, "Claude Code", "a routine"
    state: str = ""  # "Working in your apps"
    since: str = ""  # "14:05"
    steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class Waiting:
    kind: str  # "next" (it comes after this one), "timer", "routine", "preparing", "prepared"
    key: str
    text: str
    when: str
    button: str  # Cancel, Pause, Resume or Show


@dataclass(frozen=True)
class Finished:
    id: str
    time: str
    text: str  # what you asked; "" for a step with no task (from before this view, or Undo in the window)
    by: str = ""
    result: str = ""
    steps: tuple[Row, ...] = ()


@dataclass(frozen=True)
class Activity:
    now: Now | None = None
    waiting: tuple[Waiting, ...] = ()
    finished: tuple[Finished, ...] = field(default=())


STATES = {"listening": "Listening to you", "thinking": "Thinking", "acting": "Working in your apps",
          "guiding": "Showing you where to click", "asking": "Waiting for your answer",
          "paused": "Waiting for you to carry on"}


def result_words(result: str) -> str:
    return RESULTS.get(result, NOT_FINISHED)


def finished(journal: Journal, now: float | None = None, running: str = "") -> list[Finished]:
    """Today's tasks, newest first, without the one running now. A step that belongs to none is on its own."""
    tasks = {t.id: t for t in journal.tasks()}
    groups: dict[str, list[Row]] = {}
    latest: dict[str, float] = {}
    midnight = journal.midnight(now)
    for t in tasks.values():
        if t.t >= midnight and t.id != running:
            groups[t.id], latest[t.id] = [], t.t
    for row in rows(journal, now):  # newest first
        if running and row.task == running:
            continue
        key = row.task if row.task in tasks else f"step {row.id}"
        groups.setdefault(key, []).append(row)
        latest[key] = max(latest.get(key, 0.0), row.t)
    out = []
    for key in sorted(groups, key=lambda k: latest[k], reverse=True):
        steps = tuple(reversed(groups[key]))  # in the order he did them
        task = tasks.get(key)
        if task is None:
            out.append(Finished(key, steps[0].time, "", steps[0].by, "", steps))
        else:
            out.append(Finished(key, time.strftime("%H:%M", time.localtime(task.t)), task.text, task.by,
                                result_words(task.result), steps))
    return out


# ---- coming up ---------------------------------------------------------------------------


def next_run(r: Routine, now: datetime) -> datetime | None:
    """When a routine with a time runs next (up to LATE_MIN late counts as now); None for one with no time."""
    if not r.at:
        return None
    h, m = (int(x) for x in r.at.split(":"))
    for days in range(8):
        day = (now + timedelta(days=days)).replace(hour=h, minute=m, second=0, microsecond=0)
        if not on_day(r.days, day) or r.last == day.strftime("%Y-%m-%d"):
            continue
        if day + timedelta(minutes=LATE_MIN) >= now:
            return day
    return None


def day_and_time(when: datetime, now: datetime) -> str:
    days = (when.date() - now.date()).days
    day = "Today" if days <= 0 else "Tomorrow" if days == 1 else when.strftime("%A")
    return f"{day} {when.strftime('%H:%M')}"


def _routine(r: Routine, now: datetime) -> tuple[float, Waiting]:
    when = next_run(r, now)
    if r.app:
        text = f"When {r.app} opens" + (", from tomorrow" if r.last == now.strftime("%Y-%m-%d") else "")
    elif r.folder:
        text = f"When a file lands in {r.folder}"
    else:
        text = day_and_time(when, now) if when else r.at
    if r.paused:
        text = f"Paused: {text}"
    elif r.ask:
        text += ", asks you first"
    order = float("inf") if r.paused or when is None else when.timestamp()
    return order, Waiting("routine", r.id, r.request, text, "Resume" if r.paused else "Pause")


def coming_up(home: Path, timers: list[tuple[str, str, float]] = (), queued: str = "",
              now: datetime | None = None, prepared: list = ()) -> list[Waiting]:
    """What waits for its turn, soonest first: `timers` are (key, label, when it rings), `prepared` what he prepares in
    the background or has ready (prepare.Prepared)."""
    now = now or datetime.now()
    out = [(at, Waiting("timer", key, text, f"Rings {day_and_time(datetime.fromtimestamp(at), now).lower()}", "Cancel"))
           for key, text, at in timers]
    for r in Routines(home).all():
        try:
            out.append(_routine(r, now))
        except (ValueError, TypeError, AttributeError):  # a hand-edited routine: not a reason to show nothing
            continue
    waiting = [w for _, w in sorted(out, key=lambda x: x[0])]
    mine = [Waiting("prepared", p.id, p.request, "Ready to read", "Show") if p.state == "ready" else
            Waiting("preparing", p.id, p.request, "Preparing now, only reading" if p.state == "working" else
                    "Waiting to be prepared", "Cancel") for p in prepared]
    return ([Waiting("next", "", queued, "After this one", "Cancel")] if queued else []) + mine + waiting


# ---- in a terminal ----------------------------------------------------------------------------


def as_text(activity: Activity) -> list[str]:
    lines = []
    if activity.waiting:
        lines.append("Coming up")
        lines += [f"  {w.when}: {w.text}" for w in activity.waiting]
    if activity.finished:
        lines.append("Today")
        for f in activity.finished:
            who = f"  (for {f.by})" if f.by else ""
            if not f.text:
                lines += [f"  {f.time}  {s.what}{who}" for s in f.steps]
                continue
            lines.append(f"  {f.time}  {f.text}{who}  [{f.result}]")
            lines += [f"           {s.what}" + (" (taken back)" if s.state == "undone" else "") for s in f.steps]
    return lines
