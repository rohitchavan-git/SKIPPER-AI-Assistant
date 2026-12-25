"""Reminders, calendar events and mail drafts, in the Mac's own apps (#15), through AppleScript.

Your words go to the script as arguments (`on run argv`), never pasted into its text, so nothing you say can
change what the script does. macOS asks once whether SKIPPER may use each app (Automation): you answer that.
Mail drafts open in a window for you to read and send: he never sends mail himself.
"""

from __future__ import annotations

import re
import subprocess
from datetime import datetime
from typing import Callable

Run = Callable[..., subprocess.CompletedProcess]

_WHEN = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{1,2}):(\d{2}))?\s*$")
_DAY_FIRST = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?:[ T](\d{1,2}):(\d{2}))?\s*$")  # 26/12/2026
_EMAIL = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
MAX_TITLE, MAX_BODY = 200, 5000

# A date and time built from numbers, so it works whatever language and date format your Mac uses
_DATE = """
on makeDate(y, m, d, mins)
    set t to current date
    set day of t to 1
    set year of t to y
    set month of t to m
    set day of t to d
    set time of t to mins * 60
    return t
end makeDate
"""

REMINDER = _DATE + """
on run argv
    set {title, hasDate, y, m, d, mins} to {item 1 of argv, item 2 of argv, item 3 of argv as integer, \
item 4 of argv as integer, item 5 of argv as integer, item 6 of argv as integer}
    tell application "Reminders"
        if hasDate is "1" then
            set r to make new reminder with properties {name:title, remind me date:my makeDate(y, m, d, mins)}
        else
            set r to make new reminder with properties {name:title}
        end if
        return id of r
    end tell
end run
"""

DELETE_REMINDER = """
on run argv
    tell application "Reminders" to delete (first reminder whose id is (item 1 of argv))
end run
"""

EVENT = _DATE + """
on run argv
    set {title, y, m, d, mins, lasting} to {item 1 of argv, item 2 of argv as integer, item 3 of argv as integer, \
item 4 of argv as integer, item 5 of argv as integer, item 6 of argv as integer}
    set s to my makeDate(y, m, d, mins)
    tell application "Calendar"
        set c to first calendar whose writable is true
        set e to make new event at end of events of c with properties {summary:title, start date:s, \
end date:(s + lasting * 60)}
        return uid of e
    end tell
end run
"""

DELETE_EVENT = """
on run argv
    tell application "Calendar"
        repeat with c in calendars
            set found to (events of c whose uid is (item 1 of argv))
            if (count of found) > 0 then
                delete item 1 of found
                return "ok"
            end if
        end repeat
    end tell
end run
"""

DRAFT = """
on run argv
    tell application "Mail"
        set msg to make new outgoing message with properties {subject:(item 2 of argv), content:(item 3 of argv), \
visible:true}
        if (item 1 of argv) is not "" then
            tell msg to make new to recipient at end of to recipients with properties {address:(item 1 of argv)}
        end if
        activate
    end tell
end run
"""


AGENDA = """
on run argv
    set dayShift to 0
    if (count of argv) > 0 then set dayShift to (item 1 of argv) as integer
    set startD to current date
    set time of startD to 0
    set startD to startD + dayShift * days
    set endD to startD + 1 * days
    set out to ""
    try
        tell application "Calendar"
            repeat with c in calendars
                set evs to (every event of c whose start date is greater than or equal to startD and \
start date is less than endD)
                repeat with e in evs
                    set out to out & "E" & tab & ((start date of e) - startD) & tab & (summary of e) & linefeed
                end repeat
            end repeat
        end tell
    end try
    try
        tell application "Reminders"
            repeat with r in (every reminder whose completed is false)
                try
                    if (due date of r) is not missing value and (due date of r) < endD and \
(dayShift = 0 or (due date of r) >= startD) then
                        set out to out & "R" & tab & (name of r) & linefeed
                    end if
                end try
            end repeat
        end tell
    end try
    return out
end run
"""


class EverydayError(ValueError):
    """Short enough to say out loud."""


def parse_when(text: str) -> datetime | None:
    """"2026-12-26 09:30", "2026-12-26" (9 in the morning) or day first, "26/12/2026 09:30" -> datetime;
    None if it isn't one."""
    m = _WHEN.match(text or "")
    if m:
        y, mo, d, h, mi = m.groups()
    elif (m := _DAY_FIRST.match(text or "")):  # the Indian way, day first: 05/01/2027 is 5 January
        d, mo, y, h, mi = m.groups()
    else:
        return None
    try:
        return datetime(int(y), int(mo), int(d), int(h or 9), int(mi or 0))
    except ValueError:
        return None


def split_reminder(arg: str) -> tuple[str, datetime | None]:
    """"2026-12-26 09:30 | Call the bank" -> ("Call the bank", that time); "Buy milk" -> ("Buy milk", None)."""
    when, _, title = arg.partition("|") if "|" in arg else ("", "", arg)
    title = " ".join(title.split())[:MAX_TITLE]
    if not title:
        raise EverydayError("a reminder needs some words")
    at = parse_when(when) if when.strip() else None
    if when.strip() and at is None:
        raise EverydayError("give the time as 2026-12-26 09:30")
    return title, at


def split_event(arg: str) -> tuple[str, datetime, int]:
    """"2026-12-26 15:00 60 | Dentist" -> ("Dentist", that time, 60 minutes). The minutes may be left out (60)."""
    head, _, title = arg.partition("|")
    title = " ".join(title.split())[:MAX_TITLE]
    parts = head.split()
    minutes = 60
    if len(parts) == 3 and parts[2].isdigit():
        minutes = max(5, min(24 * 60, int(parts[2])))
        parts = parts[:2]
    at = parse_when(" ".join(parts))
    if at is None or not title:
        raise EverydayError("an event needs a time and a title, like 2026-12-26 15:00 60 | Dentist")
    return title, at, minutes


def split_draft(arg: str) -> tuple[str, str, str]:
    """"asha@example.com | Subject | Body" -> (to, subject, body). The address may be empty."""
    parts = [p.strip() for p in arg.split("|", 2)]
    while len(parts) < 3:
        parts.append("")
    to, subject, body = parts
    if to and not _EMAIL.match(to):
        raise EverydayError("that doesn't look like an email address")
    if not subject and not body:
        raise EverydayError("a draft needs a subject or some words")
    return to, subject[:MAX_TITLE], body.replace("\\n", "\n")[:MAX_BODY]


def _osascript(script: str, args: list[str], run: Run, timeout: float = 20) -> str:
    done = run(["osascript", "-"] + args, input=script, capture_output=True, text=True, timeout=timeout)
    if done.returncode != 0:
        err = (done.stderr or "").strip()
        if "-1743" in err or "not allowed" in err.lower():
            raise EverydayError("macOS hasn't let SKIPPER use that app yet: allow it in System Settings > "
                                "Privacy & Security > Automation")
        raise EverydayError(err.splitlines()[-1][:160] if err else "the app didn't answer")
    return (done.stdout or "").strip()


def _when_args(at: datetime | None) -> list[str]:
    if at is None:
        return ["0", "0", "0", "0", "0"]
    return ["1", str(at.year), str(at.month), str(at.day), str(at.hour * 60 + at.minute)]


def add_reminder(title: str, at: datetime | None, run: Run = subprocess.run) -> str:
    """Adds it to Reminders. Returns its id, for undo."""
    return _osascript(REMINDER, [title] + _when_args(at), run)


def delete_reminder(rid: str, run: Run = subprocess.run) -> bool:
    try:
        _osascript(DELETE_REMINDER, [rid], run)
    except EverydayError:
        return False
    return True


def add_event(title: str, at: datetime, minutes: int, run: Run = subprocess.run) -> str:
    """Adds it to your first calendar you can write to. Returns its uid, for undo."""
    return _osascript(EVENT, [title] + _when_args(at)[1:] + [str(minutes)], run)


def delete_event(uid: str, run: Run = subprocess.run) -> bool:
    try:
        return _osascript(DELETE_EVENT, [uid], run) == "ok"
    except EverydayError:
        return False


def open_draft(to: str, subject: str, body: str, run: Run = subprocess.run) -> None:
    """A new message in Mail, filled in and open for you to read and send. Never sent by him."""
    _osascript(DRAFT, [to, subject, body], run)


def when_words(at: datetime | None) -> str:
    return at.strftime("%a %d %b, %H:%M") if at is not None else ""


def parse_agenda(text: str) -> tuple[list[tuple[int, str]], list[str]]:
    """What the agenda script printed -> ([(minutes after midnight, event title)], [reminder titles])."""
    events, reminders = [], []
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if parts[0] == "E" and len(parts) >= 3:
            try:
                events.append((int(float(parts[1])) // 60, parts[2].strip()[:MAX_TITLE]))
            except ValueError:
                continue
        elif parts[0] == "R" and len(parts) >= 2 and parts[1].strip():
            reminders.append(parts[1].strip()[:MAX_TITLE])
    return sorted(events), reminders[:20]


def agenda(run: Run = subprocess.run, days_ahead: int = 0) -> tuple[list[tuple[int, str]], list[str]]:
    """Today's events (all your calendars; repeating events may be missed: Calendar's scripting doesn't list
    them) and reminders due today or overdue; with days_ahead=1, tomorrow's events and reminders. Read only."""
    return parse_agenda(_osascript(AGENDA, [str(days_ahead)], run, timeout=40))
