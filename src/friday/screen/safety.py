"""Rules enforced in code, whatever the model says.

key_risk()   key combinations that quit, close, delete, log out or send: she asks you first
text_risk()  text she must never type for you (card and ID numbers): refused outright

Clicks on Send, Delete, Pay and similar can't be recognised from pixels yet,
so for those the model is told to ask first (status "ask"); reading real
button labels through Accessibility is planned (phase 2).
"""

from __future__ import annotations

import re

from .hands import parse_keys

RISKY_KEYS: dict[frozenset[str], str] = {}


def _risky(combo: str, why: str) -> None:
    mods, key = parse_keys(combo)
    RISKY_KEYS[mods | {key}] = why


for _combo, _why in [
    ("cmd+q", "quit the app"),
    ("cmd+alt+escape", "open Force Quit"),
    ("cmd+shift+q", "log out"),
    ("cmd+alt+shift+q", "log out"),
    ("cmd+backspace", "delete or move to the Trash"),
    ("cmd+alt+backspace", "delete immediately"),
    ("cmd+shift+backspace", "empty the Trash"),
    ("cmd+alt+shift+backspace", "empty the Trash"),
    ("cmd+forwarddelete", "delete"),
    ("cmd+return", "send"),
    ("cmd+shift+d", "send the email"),
    ("cmd+alt+w", "close every window"),
    ("ctrl+cmd+q", "lock the screen"),
]:
    _risky(_combo, _why)


def key_risk(combo: str) -> str | None:
    """What a risky combination would do ("quit the app"), or None."""
    try:
        mods, key = parse_keys(combo)
    except ValueError:
        return None
    return RISKY_KEYS.get(mods | {key})


_DIGIT_RUN = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_SSN = re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)")
_AADHAAR = re.compile(r"(?<!\d)\d{4}[ -]\d{4}[ -]\d{4}(?!\d)")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")


def luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def text_risk(text: str) -> str | None:
    """Why this text must not be typed for you, or None."""
    for m in _DIGIT_RUN.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            return "it looks like a card number"
    if _SSN.search(text) or _AADHAAR.search(text):
        return "it looks like an ID number"
    for m in _IBAN.finditer(text.upper()):
        if sum(c.isdigit() for c in m.group()) >= 10:  # words like "FY24 PLAN DOCS" are not accounts
            return "it looks like a bank account number"
    return None
