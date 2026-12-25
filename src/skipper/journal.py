"""What he did, one step at a time, and which steps he can take back (plan #7, first slice).

journal.jsonl in his folder (~/.skipper), newest last, only ever added to. One line per step:

    {"id": "a1b2c3d4", "t": 1766550000.0, "line": "✓ Saved a note: “buy milk”",
     "by": "",          # who asked: "" for you, "Claude Code" for a task over the bridge
     "undo": {...},     # how to take it back, when he can
     "why": "app",      # why he can't, when he can't: app, web, screen, nothing (it changed nothing)
     "undid": ""}       # on an undo: the id of the step it took back

He can take back what he changed in his own files and settings: a note, something he remembered or forgot,
the volume, a timer. Steps on your screen (clicks, typing, keys) and opening an app or a page are recorded,
with an honest reason they can't be taken back from here. Nothing in the journal leaves your computer. It
keeps the last MAX_STEPS steps; `skipper journal --clear` starts a new one (the old one is kept as .bak).
"""

from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .checklist import DONE

UNDID = "\u21b6"  # ↶
MAX_STEPS = 2000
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

    @property
    def what(self) -> str:
        """The line without its mark: "Saved a note: “buy milk”"."""
        return self.line.removeprefix(DONE).removeprefix(UNDID).strip()


def screen_why(line: str) -> str:
    """Why a line from the screen agent can't be taken back: "screen" for a click, typing or keys; "nothing"
    for what changed nothing (a sum he worked out)."""
    return "screen" if _SCREEN.match(line) else "nothing"


class Journal:
    def __init__(self, home: Path) -> None:
        self.path = Path(home) / "journal.jsonl"
        self.started = time.time()  # "undo that" means a step from this run, never yesterday's
        self.by = ""  # who asked for the steps being taken now (set while a bridge task runs)

    # ---- writing ---------------------------------------------------------------

    def add(self, line: str, undo: dict | None = None, why: str = "", undid: str = "") -> Step | None:
        """Record one step. Never raises: a journal that can't be written must not stop the work."""
        step = Step(line=line, by=self.by, undo=undo, why="" if undo else why, undid=undid)
        record = {k: v for k, v in asdict(step).items() if v not in ("", None)}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            if self.path.stat().st_size > MAX_BYTES:
                self._trim()
        except OSError:
            return None
        return step

    def _trim(self) -> None:
        lines = self.path.read_text(encoding="utf-8").splitlines()[-MAX_STEPS:]
        tmp = self.path.with_suffix(".tmp")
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
        try:
            text = self.path.read_text(encoding="utf-8")
        except OSError:
            return []
        out = []
        for raw in text.splitlines():
            try:
                d = json.loads(raw)
                step = Step(line=str(d["line"]), id=str(d["id"]), t=float(d["t"]), by=str(d.get("by", "")),
                            undo=d.get("undo") if isinstance(d.get("undo"), dict) else None,
                            why=str(d.get("why", "")), undid=str(d.get("undid", "")))
            except (ValueError, KeyError, TypeError):
                continue  # a half-written or hand-edited line
            if step.t >= since:
                out.append(step)
        return out

    def today(self, now: float | None = None) -> list[Step]:
        lt = time.localtime(time.time() if now is None else now)
        midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        return self.steps(since=midnight)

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


@dataclass
class Row:
    """One line of the panel's "What he did today" window."""
    id: str
    time: str  # "14:05"
    what: str
    by: str
    state: str  # "undo" (he can take it back), "undone" (taken back), "" (he can't)
    undo_label: str = "Undo"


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
        out.append(Row(s.id, time.strftime("%H:%M", time.localtime(s.t)), s.what, s.by, state, label))
    return out


def journal_on(cfg) -> bool:
    return str(getattr(cfg, "journal", "on")).strip().lower() not in {"off", "false", "0", "no"}

