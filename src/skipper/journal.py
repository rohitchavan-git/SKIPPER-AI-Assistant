"""What he did, one step at a time, and which steps he can take back (plan #7, first slice).

journal.jsonl in his folder (~/.skipper), newest last, only ever added to. One line per step:

    {"id": "a1b2c3d4", "t": 1766550000.0, "line": "✓ Saved a note: “buy milk”",
     "by": "",          # who asked: "" for you, "Claude Code" for a task over the bridge
     "undo": {...},     # how to take it back, when he can
     "why": "app",      # why he can't, when he can't: app, web, screen, nothing (it changed nothing)
     "undid": "",       # on an undo: the id of the step it took back
     "task": ""}        # the task it was part of

and two per task that did something (plan #11, activity.py), one as it starts and one as it ends:

    {"task": "e5f6a7b8", "t": 1766550000.0, "ask": "open Notes and write a list", "by": ""}
    {"task": "e5f6a7b8", "end": 1766550042.0, "result": "done"}

A question he only answers isn't a task. What you asked isn't kept in Private mode, nor when it has a card or ID
number, a password or a code in it.

He can take back what he changed in his own files and settings: a note, something he remembered or forgot,
the volume, a timer. Steps on your screen (clicks, typing, keys) and opening an app or a page are recorded,
with an honest reason they can't be taken back from here. Nothing in the journal leaves your computer. It
keeps the last MAX_STEPS steps; `skipper journal --clear` starts a new one (the old one is kept as .bak).
"""

from __future__ import annotations

import json
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from .checklist import DONE

UNDID = "\u21b6"  # ↶
MAX_STEPS = 2000
ASK_CHARS = 200  # of what you asked
MAX_BYTES = 1_000_000  # past this, keep the newest MAX_STEPS steps

# Screen steps, as checklist.screen_line writes them
_SCREEN = re.compile(rf"^{DONE} (?:Clicked|Double-clicked|Right-clicked|Dragged|Typed|Pasted|Pressed|Scrolled|Chose)\b")


@dataclass
class Step:
    line: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    t: float = field(default_factory=time.time)
    by: str = ""
    undo: dict | None = None
    why: str = ""
    undid: str = ""
    task: str = ""

    @property
    def what(self) -> str:
        """The line without its mark: "Saved a note: “buy milk”"."""
        return self.line.removeprefix(DONE).removeprefix(UNDID).strip()


@dataclass
class Task:
    """One request, while he works on it and in the journal afterwards."""
    text: str
    by: str = ""  # "" for you, "Claude Code", "a routine"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    t: float = field(default_factory=time.time)
    end: float = 0.0
    result: str = ""  # how it ended: done, stopped, declined, ... "" when it hasn't, or was cut short
    kept: bool = False  # its first line is in the journal: he has done something


def kept_words(text: str, private: bool = False) -> str:
    """What you asked, as the journal keeps it."""
    from .screen.privacy import private_text
    from .screen.safety import said_secret

    if private:
        return "A request in Private mode"
    if private_text(text) or said_secret(text):  # numbers and codes, or words about a password, a PIN or a CVV
        return "A request with private details in it"
    text = " ".join(text.split())
    return text if len(text) <= ASK_CHARS else text[:ASK_CHARS - 1].rstrip() + "\u2026"


def screen_why(line: str) -> str:
    """Why a line from the screen agent can't be taken back: "screen" for a click, typing or keys; "nothing"
    for what changed nothing (a sum he worked out)."""
    return "screen" if _SCREEN.match(line) else "nothing"


class Journal:
    def __init__(self, home: Path) -> None:
        self.path = Path(home) / "journal.jsonl"
        self.started = time.time()  # "undo that" means a step from this run, never yesterday's
        self.task: Task | None = None  # the request he's working on: its steps belong to it
        self.private: Callable[[], bool] = lambda: False  # Settings > Private mode
        self._lock = threading.Lock()
        self._read: tuple[tuple[int, int], list[dict]] | None = None  # the file as last read, by size and time
        self.by = ""  # who asked for the steps being taken now (set while a bridge task runs)

    # ---- writing ---------------------------------------------------------------

    def add(self, line: str, undo: dict | None = None, why: str = "", undid: str = "") -> Step | None:
        """Record one step. Never raises: a journal that can't be written must not stop the work."""
        task = None if undid else self.task  # an Undo, from the window too, isn't a step of the task running now
        if task is not None:
            self.keep_task(task)
        step = Step(line=line, by=self.by, undo=undo, why="" if undo else why, undid=undid, task=task.id if task else "")
        return step if self._write({k: v for k, v in asdict(step).items() if v not in ("", None)}) else None

    def _write(self, record: dict) -> bool:
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                self.path.touch(mode=0o600)
                self.path.chmod(0o600)  # only you: it has what you asked, and the details an Undo puts back
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record, ensure_ascii=False) + "\n")
                if self.path.stat().st_size > MAX_BYTES:
                    self._trim()
        except OSError:
            return False
        return True

    def keep_task(self, task: Task) -> None:
        """This request is a task: he's doing something for it."""
        if task.kept:
            return
        task.kept = True
        self._write({"task": task.id, "t": task.t, "ask": kept_words(task.text, self.private()), "by": task.by})

    def end_task(self, task: Task) -> None:
        if task.kept:
            self._write({"task": task.id, "end": task.end, "result": task.result})

    def _trim(self) -> None:
        lines = self.path.read_text(encoding="utf-8").splitlines()[-MAX_STEPS:]
        tmp = self.path.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text("".join(f"{x}\n" for x in lines), encoding="utf-8")
        tmp.replace(self.path)

    def clear(self) -> int:
        """Start a new journal; the old one is kept as journal.jsonl.bak. Returns how many steps it had."""
        n = len(self.steps())
        if self.path.exists():
            self.path.replace(self.path.with_suffix(".jsonl.bak"))
        return n

    # ---- reading ---------------------------------------------------------------

    def steps(self, since: float = 0) -> list[Step]:
        out = []
        for d in self._records():
            try:
                step = Step(line=str(d["line"]), id=str(d["id"]), t=float(d["t"]), by=str(d.get("by", "")),
                            undo=d.get("undo") if isinstance(d.get("undo"), dict) else None,
                            why=str(d.get("why", "")), undid=str(d.get("undid", "")),
                            task=str(d.get("task", "")))
            except (ValueError, KeyError, TypeError):
                continue  # a half-written or hand-edited line
            if step.t >= since:
                out.append(step)
        return out

    def _records(self) -> list[dict]:
        """Every line that can be read. The Activity window looks every second, so it's read again only when it
        has changed."""
        try:
            stat = self.path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            read = self._read
            if read is not None and read[0] == stamp:
                return read[1]
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return []
        out = []
        for raw in text.splitlines():
            try:
                d = json.loads(raw)
            except ValueError:
                continue
            if isinstance(d, dict):
                out.append(d)
        self._read = (stamp, out)
        return out

    def tasks(self) -> list[Task]:
        """The tasks in the journal, oldest first."""
        out: dict[str, Task] = {}
        for d in self._records():
            try:
                if "ask" in d:
                    out[str(d["task"])] = Task(str(d["ask"]), str(d.get("by", "")), str(d["task"]), float(d["t"]),
                                               kept=True)
                elif "end" in d and str(d["task"]) in out:
                    task = out[str(d["task"])]
                    task.end, task.result = float(d["end"]), str(d.get("result", ""))
            except (ValueError, KeyError, TypeError):
                continue
        return list(out.values())

    @staticmethod
    def midnight(now: float | None = None) -> float:
        lt = time.localtime(time.time() if now is None else now)
        return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))

    def today(self, now: float | None = None) -> list[Step]:
        return self.steps(since=self.midnight(now))

    def last(self, since: float | None = None) -> Step | None:
        """His newest step that isn't an undo and hasn't been taken back (by default from this run)."""
        steps = self.steps(since=self.started if since is None else since)
        undone = {s.undid for s in steps if s.undid}
        for step in reversed(steps):
            if not step.undid and step.id not in undone:
                return step
        return None

    def undone(self, steps: list[Step] | None = None) -> set[str]:
        return {s.undid for s in (self.steps() if steps is None else steps) if s.undid}


_DAY = 86400
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def when_asked(text: str, now: float | None = None) -> tuple[float, float] | None:
    """The days "yesterday", "last week", "on Monday" or "12/11/2026" means, as (from, until); None: not a day."""
    now = time.time() if now is None else now
    today = Journal.midnight(now)

    def back(days: int) -> float:  # midnight that many days ago, whatever the clocks did in between
        return Journal.midnight(today - days * _DAY + _DAY / 2)

    t = re.sub(r"^(?:on|for|in) ", "", " ".join((text or "").lower().split()))
    weekday = time.localtime(now).tm_wday
    if t in {"today", "aaj", "\u0906\u091c"}:
        return today, now + 1
    if t in {"yesterday", "kal", "\u0915\u0932", "\u0915\u093e\u0932"}:
        return back(1), today
    if t == "this week":
        return back(weekday), now + 1
    if t == "last week":
        return back(weekday + 7), back(weekday)
    if t in {"this month", "last month"}:
        lt = time.localtime(now)
        first = time.mktime((lt.tm_year, lt.tm_mon, 1, 0, 0, 0, 0, 0, -1))
        if t == "this month":
            return first, now + 1
        return time.mktime((lt.tm_year, lt.tm_mon - 1, 1, 0, 0, 0, 0, 0, -1)), first
    name = t.removeprefix("last ")
    if name in _WEEKDAYS:
        ago = (weekday - _WEEKDAYS.index(name)) % 7 or 7
        return back(ago), back(ago - 1)
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t) or re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        a, b, c = (int(x) for x in m.groups())
        y, mo, d = (a, b, c) if a > 31 else (c, b, a)  # day first
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return time.mktime((y, mo, d, 0, 0, 0, 0, 0, -1)), time.mktime((y, mo, d + 1, 0, 0, 0, 0, 0, -1))
    return None


def past_tasks(journal: "Journal", about: str, now: float | None = None) -> tuple[list[Task], bool]:
    """What you asked him on those days, or with all these words in it (or in a step), newest first. And whether it
    was by day."""
    tasks = journal.tasks()
    running = journal.task.id if journal.task is not None else ""  # this very question
    tasks = [t for t in tasks if t.id != running]
    days = when_asked(about, now)
    if days is not None:
        return [t for t in reversed(tasks) if days[0] <= t.t < days[1]], True
    words = [w for w in re.findall(r"\w+", (about or "").lower()) if w not in {"the", "a", "my", "to", "for", "of"}]
    if not words:
        return [], False
    steps: dict[str, str] = {}
    for s in journal.steps():
        if s.task:
            steps[s.task] = f"{steps.get(s.task, '')} {s.what}".lower()
    return [t for t in reversed(tasks) if
            all(w in f"{t.text.lower()} {steps.get(t.id, '')}" for w in words)], False


@dataclass(frozen=True)
class Row:
    """One step in the panel's Activity window."""
    id: str
    time: str  # "14:05"
    what: str
    by: str
    state: str  # "undo" (he can take it back), "undone" (taken back), "" (he can't)
    undo_label: str = "Undo"
    task: str = ""
    t: float = 0.0


_UNDO_LABELS = {"untrash": "Put back", "restore_copy": "Put the copy back", "file": "Move to Trash"}


def rows(journal: "Journal", now: float | None = None) -> list[Row]:
    """Today's steps for the panel, newest first, without the undo lines themselves."""
    steps = journal.today(now)
    undone = journal.undone(steps)
    out = []
    for s in reversed(steps):
        if s.undid:
            continue
        state = "undone" if s.id in undone else "undo" if s.undo else ""
        label = _UNDO_LABELS.get(str((s.undo or {}).get("kind", "")), "Undo")
        out.append(Row(s.id, time.strftime("%H:%M", time.localtime(s.t)), s.what, s.by, state, label, s.task, s.t))
    return out


def journal_on(cfg) -> bool:
    return str(getattr(cfg, "journal", "on")).strip().lower() not in {"off", "false", "0", "no"}

