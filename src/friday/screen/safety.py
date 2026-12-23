"""Rules enforced in code, whatever the model says.

key_risk()    key combinations that quit, close, delete, log out or send: she asks you first
              (with Full access, only for the ones that can't be undone: see FULL_ACCESS_ASKS)
text_risk()   text she must never type for you (card and ID numbers): refused outright
money_risk()  words that mean a step spends money: with Full access she still asks first

button_risk() what clicking a button with this real label does (read through Accessibility,
              screen/ax.py): send, delete, pay... She asks first unless you already said yes
              (with Full access, only for money and for what can't be undone)

The model is also told to ask before such clicks (status "ask"); the label check catches it when it
forgets, and when the button under the click isn't the one it meant.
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


# With Full access she presses the risky keys above without asking, except these: they can't be
# undone (or, logging out, they end everything you have open).
FULL_ACCESS_ASKS = {"delete immediately", "empty the Trash", "log out"}


# (pattern, what clicking it does, can it be undone?) for button labels, in English, Hindi and Marathi.
_BUTTONS = [
    (r"delete (?:immediately|permanently|forever)|permanently delete|empty (?:the )?(?:trash|bin)|"
     r"erase|delete (?:my |this |your )?account|factory reset|format", "delete it for good", False),
    (r"shut ?down|restart|log ?out|log off", "end everything you have open", False),
    (r"send|send now|reply|reply all|post|publish|tweet|submit|share", "send or post it", True),
    (r"delete|remove|trash|move to (?:the )?trash|discard|uninstall|sign out", "delete or remove it", True),
]
_BUTTONS_HI_MR = [
    (r"भेजें|भेजो|भेजिए|पाठवा|पाठव|पोस्ट|सबमिट|शेयर", "send or post it", True),
    (r"हटाएँ|हटाएं|हटाओ|डिलीट|हटवा|काढून टाका", "delete or remove it", True),
]


def button_risk(label: str) -> tuple[str, bool] | None:
    """(what clicking it does, can it be undone) for a button labelled like this, or None."""
    low = " ".join((label or "").lower().split())
    if not low:
        return None
    for pattern, what, undoable in _BUTTONS:
        if re.search(rf"\b(?:{pattern})\b", low):
            return what, undoable
    for pattern, what, undoable in _BUTTONS_HI_MR:
        if re.search(pattern, low):
            return what, undoable
    return None


def key_risk(combo: str) -> str | None:
    """What a risky combination would do ("quit the app"), or None."""
    try:
        mods, key = parse_keys(combo)
    except ValueError:
        return None
    return RISKY_KEYS.get(mods | {key})


# Paying, buying, ordering, subscribing, transferring: in English, Hindi, Marathi and Hinglish.
_SPEND = re.compile(
    r"\b(?:pay|pays|paying|paid|payments?|purchas\w*|buy|buying|checkout|check out|"
    r"place (?:the |your |this )?order|order now|confirm (?:the |your )?order|subscrib\w*|donat\w*|"
    r"(?:money|bank|wire|fund) transfer|transfer(?:ring)? (?:money|funds)|send(?:ing)? money|"
    r"upi|gpay|google pay|paytm|phonepe|bhim|wallet|credit card|debit card|"
    r"(?:rupees?|rupaye|paise|paisa) (?:bhej|de|kharch)\w*|kharid\w*|khareed\w*|bhugtan)\b|"
    r"पेमेंट|भुगतान|ख़?रीद|ऑर्डर (?:कर|दे|प्लेस)|विकत|खरेदी|पैसे (?:पाठव|भेज|दे|ख़?र्च)",
    re.IGNORECASE,
)
# A price on its own: on a web page or in a store it may be what a click spends; in a note it's only text.
_PRICE = re.compile(r"[₹$€£]|\b(?:rs\.?|rupees?|rupaye|paise|paisa)\b|पैसे|रुपय|रुपए", re.IGNORECASE)

# Apps where money can't move: writing "₹2,345" into a note or a document spends nothing.
NO_MONEY_APPS = ("notes", "textedit", "pages", "numbers", "keynote", "calculator", "finder", "reminders",
                 "calendar", "stickies", "preview", "freeform", "microsoft word", "microsoft excel", "terminal")


def money_risk(*texts: str, prices: bool = True) -> bool:
    """Do these words (what she says, her question, what she'd type) mean spending money?
    With prices=False a price alone ("order #1042 came to ₹2,345") doesn't: paying, buying or sending does."""
    return any(_SPEND.search(t or "") or (prices and _PRICE.search(t or "")) for t in texts)


def no_money_app(app: str) -> bool:
    """Is this an app where a price is only text (Notes, TextEdit, Calculator...)?"""
    low = (app or "").strip().lower()
    return bool(low) and any(low == a or low.startswith(a + " ") for a in NO_MONEY_APPS)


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
