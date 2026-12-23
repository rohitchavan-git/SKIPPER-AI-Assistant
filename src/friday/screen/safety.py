"""Rules enforced in code, whatever the model says.

key_risk()      key combinations that quit, close, delete, log out or send: she asks you first
                (with Full access, only for the ones that can't be undone: see FULL_ACCESS_ASKS)
text_risk()     text she must never type for you (card, PAN, Aadhaar, SSN, bank account details): refused
field_risk()    fields she must never type into (passwords, one-time codes, PINs, CVVs): refused
said_secret()   she says she is typing a password, OTP or PIN: whatever she types then is refused
money_risk()    words that mean a step spends money: with Full access she still asks first

button_risk()   what clicking a button with this real label does (read through Accessibility,
                screen/ax.py): send, delete... She asks first unless you already said yes to it by name
                (with Full access, only for what can't be undone, and for sending once she has read
                something you didn't write: see reads_others)
money_label()   a button, link or menu item that spends money ("Pay ₹499", "Recharge", "बुक करें"):
                she always asks, at that click
submit_stop()   Submit and Apply on a form or a job application: she never clicks them; she stops and
                hands the form to you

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


SENDS = "send or post it"  # what a Send, Reply, Post or Share button does
SUBMITS = "submit it"

# (pattern, what clicking it does, can it be undone?) for button labels, in English, Hindi and Marathi.
_BUTTONS = [
    (r"delete (?:immediately|permanently|forever)|permanently delete|empty (?:the )?(?:trash|bin)|"
     r"erase|delete (?:my |this |your )?account|factory reset|format", "delete it for good", False),
    (r"shut ?down|restart|log ?out|log off", "end everything you have open", False),
    (r"send|send now|reply|reply all|post|publish|tweet|share", SENDS, True),
    (r"delete|remove|trash|move to (?:the )?trash|discard|uninstall|sign out", "delete or remove it", True),
]
_BUTTONS_HI_MR = [
    (r"भेजें|भेजो|भेजिए|पाठवा|पाठव|पोस्ट|शेयर", SENDS, True),
    (r"हटाएँ|हटाएं|हटाओ|डिलीट|हटवा|काढून टाका", "delete or remove it", True),
]
# A button that says only "Apply" may send a job application (Naukri's does) or apply a filter: she asks,
# with Full access too. ("Apply coupon", "Apply filters" say what they apply, so they don't ask.)
_APPLY_ALONE = re.compile(r"apply(?: on (?:the )?company (?:site|website))?|आवेदन|अर्ज")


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
    if _APPLY_ALONE.fullmatch(low):
        return SUBMITS, False
    return None


# ---- buttons, links and menu items, not rows, cells or fields ---------------------------------

# Rows of a list, cells, headings and fields: their labels are content (a mail's subject, a file's name),
# not something a click does.
CONTENT_ROLES = {"AXRow", "AXCell", "AXOutlineRow", "AXHeading", "AXTextField", "AXTextArea", "AXComboBox",
                 "AXTable", "AXList", "AXOutline", "AXWebArea", "AXDocument"}
CONTROL_ROLES = {"AXButton", "AXLink", "AXMenuItem", "AXMenuButton", "AXPopUpButton", "AXMenuBarItem"}
SHORT_LABEL = 4  # words: a web page's clickable text that isn't marked as a button ("Pay ₹499"), not a mail subject


def is_control(label: str, role: str = "AXButton", in_list: bool = False) -> bool:
    """Is a click here a button press (a button, link or menu item, or a short clickable text), not a row of
    a list, a cell or a field, whose label is only content?"""
    if in_list or role in CONTENT_ROLES:
        return False
    return role in CONTROL_ROLES or len((label or "").split()) <= SHORT_LABEL


# Submit and Apply: she fills a form in, and you send it. Never clicked, in any mode.
_SUBMIT = re.compile(
    r"\b(?:submit(?: (?:application|form|now|request|details|answers?))?|send (?:my |your |the )?application|"
    r"apply now|easy apply|quick apply|1-click apply|one-click apply|"
    r"apply (?:for|to) (?:this |the )?(?:job|role|position|opening))\b|"
    r"सबमिट|आवेदन (?:करें|करे|भेजें|जमा करें)|अर्ज (?:करा|सादर करा|पाठवा)|सादर करा",
    re.IGNORECASE,
)


def submit_stop(label: str, role: str = "AXButton", in_list: bool = False) -> bool:
    """Does this button submit a form or send an application? She never clicks those: she hands over."""
    low = " ".join((label or "").lower().split())
    return bool(low) and is_control(low, role, in_list) and bool(_SUBMIT.search(low))


def key_risk(combo: str) -> str | None:
    """What a risky combination would do ("quit the app"), or None."""
    try:
        mods, key = parse_keys(combo)
    except ValueError:
        return None
    return RISKY_KEYS.get(mods | {key})


# Paying, buying, ordering, subscribing, transferring, recharging, booking: actions, in English, Hindi,
# Marathi and Hinglish. Not nouns: "Payment received", a wallet or a UPI ID spend nothing.
_SPEND = re.compile(
    r"\b(?:pay|pays|paying|pay now|purchase|purchasing|buy|buying|checkout|check out|"
    r"proceed to (?:pay|payment|checkout)|continue to (?:pay|payment)|"
    r"place (?:the |your |this |my )?order|order now|confirm (?:the |your )?order|"
    r"complete (?:the |your )?(?:order|purchase)|"
    r"subscrib\w*\b(?!\s+to\s+(?:the\s+|our\s+|my\s+)?(?:newsletters?|channels?|updates|mailing lists?|e-?mails?))|"
    r"donate|donating|donate now|"
    r"(?:money|bank|wire|fund) transfer|transfer(?:ring)? (?:money|funds)|send(?:ing)? money|add(?:ing)? money|"
    r"top[- ]?up|recharg\w*|book(?:ing)? (?:the |your |my |a )?(?:\w+ )?(?:tickets?|seats?|flights?|hotel|room|cab)|"
    r"authori[sz]e (?:the )?payment|"
    r"spends? money|spending money|"
    r"(?:rupees?|rupaye|paise|paisa) (?:bhej|de|kharch)\w*|kharid\w*|khareed\w*|"
    r"(?:bhugtan|payment|pay|recharge|order) (?:kar|karo|kardo|kar do|kijiye|karun|karungi)\w*)\b|"
    r"भुगतान कर|पेमेंट कर|ख़?रीद|ऑर्डर (?:कर|दे|प्लेस)|सदस्यता ले|दान कर|रिचार्ज|"
    r"विकत|खरेदी|सदस्यत्व घ्या|देणगी द्या|भरणा करा|पैसे (?:पाठव|भेज|दे|ख़?र्च|भर)",
    re.IGNORECASE,
)
# Only on a button, link or menu item: these words on their own may be in anything you read, and booking a
# table or an appointment is often free.
_SPEND_BUTTON = re.compile(
    r"\b(?:renew\w*|upgrade\w*|start (?:my |your |a |the )?(?:free )?trial|try (?:it )?free|"
    r"authori[sz]e|book|pay (?:₹|rs|inr)|confirm (?:and|&) pay|get premium|go premium|buy premium)\b|"
    r"अपग्रेड|नवीनीकरण|बुक",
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


def money_label(label: str, role: str = "AXButton", in_list: bool = False) -> bool:
    """Does clicking a button, link or menu item labelled like this spend money? A row of a list ("Rahul
    Verma · Payment") or a field never does, whatever it says."""
    low = " ".join((label or "").split())
    if not low or not is_control(low, role, in_list):
        return False
    return bool(_SPEND.search(low) or _SPEND_BUTTON.search(low))


_AMOUNT = re.compile(r"(?:[₹$€£]|\b(?:rs\.?|inr)\s?)\s?\d[\d,]*(?:\.\d+)?|"
                     r"\b\d[\d,]*(?:\.\d+)?\s?(?:rupees?|rupaye|रुपये|रुपए|रुपया)", re.IGNORECASE)


def amount_in(*texts: str) -> str:
    """The first amount of money written in these ("₹499", "Rs. 1,250"), or ""."""
    for t in texts:
        m = _AMOUNT.search(t or "")
        if m:
            return m.group().strip()
    return ""


# Apps where what's on screen is mostly written by someone else: web pages, mail, messages, PDFs. Once she
# has looked at one, a Send, Post or Share may be what that text told her to do, so Full access asks first.
READING_APPS = ("safari", "chrome", "chromium", "firefox", "arc", "edge", "brave", "opera", "vivaldi", "orion",
                "duckduckgo", "comet", "atlas", "mail", "gmail", "outlook", "spark", "airmail", "thunderbird",
                "mimestream", "superhuman", "messages", "whatsapp", "telegram", "signal", "slack", "discord",
                "teams", "skype", "messenger", "wechat", "zoom", "preview", "acrobat", "reader", "books",
                "kindle", "skim")
# Chat apps: Return sends what's in the box.
CHAT_APPS = ("messages", "whatsapp", "telegram", "signal", "slack", "discord", "teams", "skype", "messenger",
             "wechat")


def _app_is(app: str, names: tuple[str, ...]) -> bool:
    low = (app or "").strip().lower()
    return any(re.search(rf"\b{re.escape(n)}\b", low) for n in names)


def reads_others(app: str) -> bool:
    """Is what this app shows mostly written by someone else? An unknown app ("") counts: she can't tell."""
    return not (app or "").strip() or _app_is(app, READING_APPS)


def chat_app(app: str) -> bool:
    """Does Return send the message in this app?"""
    return _app_is(app, CHAT_APPS)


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


_AADHAAR_RUN = re.compile(r"(?<!\d)[2-9]\d{11}(?!\d)")  # Aadhaar never starts with 0 or 1
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_ACCOUNT = re.compile(r"(?<!\d)\d{9,18}(?!\d)")

# Verhoeff's check, which every Aadhaar number passes (and nine in ten other 12-digit numbers don't).
_V_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
        [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
        [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
        [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_V_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
        [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
        [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff_ok(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _V_D[c][_V_P[i % 8][int(ch)]]
    return c == 0


def text_risk(text: str) -> str | None:
    """Why this text must not be typed for you, or None."""
    for m in _DIGIT_RUN.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            return "it looks like a card number"
    if _SSN.search(text) or _AADHAAR.search(text):
        return "it looks like an ID number"
    if any(verhoeff_ok(m.group()) for m in _AADHAAR_RUN.finditer(text)):
        return "it looks like an Aadhaar number"
    up = text.upper()
    if _PAN.search(up):
        return "it looks like a PAN"
    if _IFSC.search(up) and _ACCOUNT.search(text):
        return "it looks like bank account details"
    for m in _IBAN.finditer(up):
        if sum(c.isdigit() for c in m.group()) >= 10:  # words like "FY24 PLAN DOCS" are not accounts
            return "it looks like a bank account number"
    return None


# ---- fields she never types into -----------------------------------------------------------

# A field's label (its title, placeholder or the label beside it). "PIN code" and "Pincode" are where you
# live; "Coupon code" and "Promo code" are fine too.
_SECRET_FIELDS = [
    (re.compile(r"\b(?:password|passcode|pass code|passphrase)\b|पासवर्ड|पासकोड|संकेतशब्द|गुप्त शब्द",
                re.IGNORECASE), "it's a password field"),
    (re.compile(r"\b(?:otp|one[- ]time|verification code|security code|auth(?:entication)? code|2fa|two[- ]factor|"
                r"authenticator|confirmation code|login code|sign[- ]in code)\b|ओटीपी|सत्यापन कोड|पडताळणी कोड",
                re.IGNORECASE), "it's a one-time code field"),
    (re.compile(r"\b(?:cvv\d?|cvc\d?|csc|card verification|card security)\b", re.IGNORECASE),
     "it's a card security code field"),
    (re.compile(r"\b(?:m|upi |atm |card |t-?|transaction |secure )?pin\b(?!\s*-?\s*code)|\bmpin\b|"
                r"यूपीआई पिन|एमपिन|पिन(?! कोड)", re.IGNORECASE), "it's a PIN field"),
]


def field_risk(label: str = "", secure: bool = False) -> str | None:
    """Why she must not type into a field with this label (or a password field: secure), or None."""
    if secure:
        return "it's a password field"
    for pattern, why in _SECRET_FIELDS:
        if pattern.search(label or ""):
            return why
    return None


def said_secret(said: str) -> str | None:
    """She says she is typing a password, an OTP, a PIN or a CVV: why what she types then is refused."""
    why = field_risk(said)
    return why.replace("it's a ", "it's for a ").replace(" field", "") if why else None
