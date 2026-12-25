"""'5m', '90 seconds', '1h30m', 'an hour and a half' -> seconds, and back to speech."""

from __future__ import annotations

import re

_UNIT = {
    "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
    "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60,
    "s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1,
}
_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60,
}
_NUM = r"(\d+(?:\.\d+)?|forty five|" + "|".join(sorted((w for w in _WORDS if " " not in w), key=len, reverse=True)) + ")"
_UNITS = "|".join(sorted(_UNIT, key=len, reverse=True))
_PART = re.compile(_NUM + r"\s*(" + _UNITS + r")(?![a-zA-Z])", re.I)
_LEAD = re.compile(r"^\s*(?:(?:" + _NUM + r")\s*(?:" + _UNITS + r")(?![a-zA-Z])(?:\s*(?:and\s+)?(?:a\s+half\b)?)?[\s,]*(?:and\s+)?)+", re.I)

MAX_SECONDS = 24 * 3600


def _num(word: str) -> float:
    word = word.lower()
    return float(_WORDS[word]) if word in _WORDS else float(word)


def parse_duration(text: str) -> tuple[int, str] | None:
    """Leading duration in `text` -> (seconds, the rest). None if it does not start with one.
    A bare number means minutes ("timer 5")."""
    text = text.strip()
    bare = re.match(r"^(\d{1,4})(?:\s+(.*))?$", text)
    if bare and not _PART.match(text):
        seconds = int(bare.group(1)) * 60
        return (seconds, (bare.group(2) or "").strip()) if 0 < seconds <= MAX_SECONDS else None
    lead = _LEAD.match(text)
    if not lead:
        return None
    head, rest = lead.group(0), text[lead.end() :]
    seconds = 0.0
    for m in _PART.finditer(head):
        seconds += _num(m.group(1)) * _UNIT[m.group(2).lower()]
    if re.search(r"\band\s+a\s+half\b|\s+a\s+half\b", head, re.I):
        last = list(_PART.finditer(head))[-1]
        seconds += _UNIT[last.group(2).lower()] / 2
    seconds = int(round(seconds))
    if not 0 < seconds <= MAX_SECONDS:
        return None
    rest = re.sub(r"^(?:for|called|named|labelled|labeled)\s+", "", rest.strip(), flags=re.I)
    return seconds, rest.strip(" .,!")


def say_duration(seconds: int) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    parts = []
    for value, unit in ((h, "hour"), (m, "minute"), (s, "second")):
        if value:
            parts.append(f"{value} {unit}{'s' if value != 1 else ''}")
    if not parts:
        return "0 seconds"
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
