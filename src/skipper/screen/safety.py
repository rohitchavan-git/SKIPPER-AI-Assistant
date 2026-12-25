"""Rules enforced in code, whatever the model says.

key_risk()      key combinations that quit, close, delete, log out or send: he asks you first
                (with Full access, only for the ones that can't be undone: see FULL_ACCESS_ASKS)
text_risk()     text he must never type for you (card, PAN, Aadhaar, SSN, bank account details): refused
field_risk()    fields he must never type into (passwords, one-time codes, PINs, CVVs): refused
said_secret()   he says he is typing a password, OTP or PIN: whatever he types then is refused
money_risk()    words that mean a step spends money: with Full access he still asks first

button_risk()   what clicking a button with this real label does (read through Accessibility,
                screen/ax.py): send, delete, accept terms, change a password... He asks first unless
                you already said yes to it by name (with Full access too, for all but quitting, closing
                and deleting to the Trash: see full_access_free)
security_pane() a System Settings page about security or accounts (Privacy & Security, Passwords...):
                any switch or button there asks first, in every mode
click_only()    a question about money or about something that can't be taken back: a spoken yes
                doesn't answer it, only the Yes button (or a typed y in a terminal)
money_label()   a button, link or menu item that spends money ("Pay ₹499", "Recharge", "बुक करें"):
                he always asks, at that click
submit_stop()   Submit and Apply on a form or a job application: he never clicks them; he stops and
                hands the form to you

The model is also told to ask before such clicks (status "ask"); the label check catches it when it
forgets, and when the button under the click isn't the one it meant.
"""

from __future__ import annotations

import re

from ..languages import PHRASES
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


# With Full access he presses the risky keys above without asking, except these: they can't be
# undone (or, logging out, they end everything you have open), and sending can't be taken back.
FULL_ACCESS_ASKS = {"delete immediately", "empty the Trash", "log out", "send", "send the email",
                    "send the message"}


SENDS = "send or post it"  # what a Send, Reply, Post or Share button does
SUBMITS = "submit it"
ACCEPTS = "accept terms or give permission"  # Accept, I agree, Allow, Trust this computer
SECURITY = "change a security or account setting"  # Change password, Turn off two-factor, Revoke access

# What can't be taken back once it's done (buttons, and the keys above): only the Yes button answers a question
# about one of these, never a spoken yes (#1; see click_only).
PERMANENT = {SENDS, SUBMITS, ACCEPTS, "delete it for good", "end everything you have open",
             "delete immediately", "empty the Trash", "log out", "send", "send the email", "send the message"}

# A button that refuses ("Don't Allow", "Reject all", "Decline") never needs a yes, whatever else it says.
_REFUSES = re.compile(r"^(?:don'?t|do not|never|not now|reject|decline|deny|disallow|no thanks|cancel|"
                      r"नहीं|नको|अस्वीकार|मना)\b", re.IGNORECASE)

# (pattern, what clicking it does, can it be undone?) for button labels, in English, Hindi and Marathi.
_BUTTONS = [
    (r"delete (?:immediately|permanently|forever)|permanently delete|empty (?:the )?(?:trash|bin)|"
     r"erase|delete (?:my |this |your )?account|factory reset|format", "delete it for good", False),
    (r"change (?:your |my |the )?(?:password|passcode|pin|e-?mail(?: address)?|phone(?: number)?|"
     r"mobile(?: number)?|recovery \w+|username)|reset (?:your |my |the )?(?:password|passcode)|"
     r"update (?:your |my |the )?(?:password|e-?mail|phone(?: number)?|mobile(?: number)?|recovery \w+)|"
     r"(?:turn off|disable|remove|switch off) (?:the )?(?:two[- ]factor|2fa|two[- ]step|2[- ]step|"
     r"multi[- ]factor|mfa|passkeys?|passcode|password|screen lock|find my(?: mac| iphone| device)?|"
     r"filevault|firewall|lockdown mode|gatekeeper|login password)\w*|"
     r"(?:remove|forget|sign out of|log out of|log out from) (?:this |all |all other |other )?(?:devices?|sessions?)|"
     r"(?:sign|log) out (?:of )?(?:all|everywhere|other)\w*|revoke(?: access| all)?|transfer ownership|"
     r"make (?:it |this )?public|change (?:visibility|permissions|sharing|who can \w+)|"
     r"deactivate(?: (?:my |your |this )?account)?|close (?:my |your |this )?account|"
     r"(?:add|remove) (?:a )?(?:recovery|trusted|backup) (?:e-?mail|phone|number|contact|key|device)",
     SECURITY, True),
    (r"accept(?: all(?: cookies)?| cookies| (?:the )?terms\w*| and continue| & continue| invitation| invite)?|"
     r"i accept|agree(?: and continue| & continue| to (?:the |all )?\w+)?|i agree|i consent|consent|"
     r"(?:always )?allow(?: access| all| always| once| while using(?: the)? app| full access)?|"
     r"grant(?: access| permission\w*)?|give (?:full )?access|trust(?: this (?:computer|device|mac|app))?",
     ACCEPTS, False),
    (r"shut ?down|restart|log ?out|log off", "end everything you have open", False),
    (r"send|send now|reply|reply all|post|publish|tweet|share", SENDS, False),  # can't be unsent
    (r"delete|remove|trash|move to (?:the )?trash|discard|uninstall|sign out", "delete or remove it", True),
]
_BUTTONS_HI_MR = [
    (r"पासवर्ड बदल|पासवर्ड रीसेट|ईमेल बदल|मोबाइल नंबर बदल|मोबाईल नंबर बदल|फोन नंबर बदल", SECURITY, True),
    (r"(?<!अ)स्वीकार|(?<!अ)सहमत|अनुमति दें|अनुमती द्या|परवानगी द्या|इजाज़त दें|इजाजत दें|मान्य करा|मान्य आहे",
     ACCEPTS, False),
    (r"भेजें|भेजो|भेजिए|पाठवा|पाठव|पोस्ट|शेयर", SENDS, False),
    (r"हटाएँ|हटाएं|हटाओ|डिलीट|हटवा|काढून टाका", "delete or remove it", True),
]
# A button that says only "Apply" may send a job application (Naukri's does) or apply a filter: he asks,
# with Full access too. ("Apply coupon", "Apply filters" say what they apply, so they don't ask.)
_APPLY_ALONE = re.compile(r"apply(?: on (?:the )?company (?:site|website))?|आवेदन|अर्ज")


def button_risk(label: str) -> tuple[str, bool] | None:
    """(what clicking it does, can it be undone) for a button labelled like this, or None."""
    low = " ".join((label or "").lower().split())
    if not low or _REFUSES.search(low):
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


def full_access_free(does: str, undoable: bool) -> bool:
    """With Full access, does a button that does this need no yes? Only what can be undone and isn't
    sending or a security setting: quitting, closing, deleting to the Trash (#1)."""
    return undoable and does not in {SENDS, SECURITY}


# System Settings pages about security, privacy and accounts: a switch there can let an app see your screen,
# read your files or control your Mac, or lock you out. Any click there asks first, in every mode.
SETTINGS_APPS = ("system settings", "system preferences")
_SECURITY_PANES = re.compile(
    r"privacy|security|users? & groups|touch id|password|passkey|lock screen|login (?:items|password)|"
    r"sharing|firewall|filevault|apple (?:account|id)|internet accounts|profiles|device management|"
    r"accessibility|screen (?:& system audio )?recording|full disk access|input monitoring|automation|"
    r"location services|camera|microphone|contacts|developer tools|app management|"
    r"system & app protection|device control|remote (?:login|management)|screen sharing|file sharing|"
    r"गोपनीयता|सुरक्षा|पासवर्ड|गोपनीयता", re.IGNORECASE)
SETTING_ROLES = {"AXCheckBox", "AXSwitch", "AXButton", "AXPopUpButton", "AXMenuButton", "AXRadioButton",
                 "AXSlider", "AXMenuItem", "AXLink", "AXCell", "AXRow"}


def settings_app(app: str) -> bool:
    low = (app or "").strip().lower()
    return any(low == a or low.startswith(a + " ") for a in SETTINGS_APPS)


def security_pane(app: str, window: str) -> bool:
    """Is System Settings in front, on a page about security, privacy or accounts?"""
    return settings_app(app) and bool(_SECURITY_PANES.search(window or ""))


def click_only(question: str) -> bool:
    """A question a spoken yes doesn't answer: it spends money, or it says it can't be taken back (#1). Only
    the Yes button, or a typed y in a terminal, says yes to it. A spoken no always counts."""
    return money_risk(question) or any(t in (question or "") for t in PHRASES["no_undo"].values())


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


# Submit and Apply: he fills a form in, and you send it. Never clicked, in any mode.
_SUBMIT = re.compile(
    r"\b(?:submit(?: (?:application|form|now|request|details|answers?))?|send (?:my |your |the )?application|"
    r"apply now|easy apply|quick apply|1-click apply|one-click apply|"
    r"apply (?:for|to) (?:this |the )?(?:job|role|position|opening))\b|"
    r"सबमिट|आवेदन (?:करें|करे|भेजें|जमा करें)|अर्ज (?:करा|सादर करा|पाठवा)|सादर करा",
    re.IGNORECASE,
)


def submit_stop(label: str, role: str = "AXButton", in_list: bool = False) -> bool:
    """Does this button submit a form or send an application? He never clicks those: he hands over."""
    low = " ".join((label or "").lower().split())
    return bool(low) and is_control(low, role, in_list) and bool(_SUBMIT.search(low))


# Trades: buying or selling shares, funds or crypto. He never places one, in any mode and even with your yes:
# he fills the order in (stock, quantity, price) and you press Buy or Sell. Alerts, watchlists and charts are
# fine. These buttons are trades anywhere; Buy, Place order and Confirm are trades too in a trading context.
TRADES = "place a trade"
_TRADE_BUTTON = re.compile(
    r"\b(?:sell|sell now|sell all|square[- ]?off(?: all)?|exit (?:all|position|positions|trade)|close position|"
    r"redeem(?: now| all)?|withdraw(?: funds| money| now)?|start (?:a |an |my |the )?sip|invest(?: now| more)?|"
    r"place (?:buy|sell) order|swipe to (?:buy|sell)|slide to (?:buy|sell)|confirm (?:buy|sell)|"
    r"buy (?:\d+|more|now)(?: shares?| units?| lots?)?|sell \d+(?: shares?| units?| lots?)?|modify order|"
    r"convert position|bech(?:o|do|na|en)?|bech do|sell kar\w*)\b|"
    r"बेच|विका|विकणे|विक्री करा|विक्री|रिडीम|निवेश करें|निवेश करा|गुंतवणूक करा|एसआयपी सुरू|एसआईपी शुरू",
    re.IGNORECASE,
)
_TRADE_IN_CONTEXT = re.compile(r"\b(?:buy|place order|confirm(?: order)?|submit order|review order|proceed|"
                               r"खरीदें|खरेदी करा)\b|खरीदें|खरेदी करा", re.IGNORECASE)
_TRADE_WORDS = re.compile(
    r"\b(?:shares?|(?<!in )(?<!of )stocks?|equity|nse|bse|demat|f&o|nifty|sensex|sip|mutual funds?|portfolio|"
    r"holdings?|positions?|crypto|bitcoin|btc|ethereum|ipo|broker|trading|limit order|market order|"
    r"stop[- ]?loss|ltp|sell|square[- ]?off|redeem|bech\w*)\b|शेअर|शेयर|म्युच्युअल|पोर्टफोलियो|स्टॉक|बेच|विक",
    re.IGNORECASE,
)
TRADING_APPS = ("indmoney", "zerodha", "kite", "groww", "upstox", "angel one", "dhan", "5paisa", "paytm money",
                "icici direct", "hdfc sky", "kotak neo", "motilal", "sharekhan", "fyers", "mstock", "robinhood",
                "webull", "interactive brokers", "trader workstation", "etoro", "coinbase", "binance", "wazirx",
                "coindcx", "vested", "smallcase", "kuvera", "et money", "tradingview")


def trading(*texts: str, app: str = "") -> bool:
    """Is this about trading shares, funds or crypto: a broker's app or site in front, or words about it?"""
    names = (app or "").lower()
    return any(n in names for n in TRADING_APPS) or any(_TRADE_WORDS.search(t or "") for t in texts) \
        or any(n in (t or "").lower() for t in texts for n in TRADING_APPS)


# "Position" and "portfolio" are job words too. These say that one is held, sized or closed: shares, whatever else
# the request is about.
_HELD = re.compile(
    r"\b(?:clos(?:e|ing)|exit(?:ing)?|squar(?:e|ing)|reduc(?:e|ing)|trim(?:ming)?|increas(?:e|ing)|averag(?:e|ing)|"
    r"hedg(?:e|ing)|convert(?:ing)?|roll(?:ing)?|cover(?:ing)?|liquidat(?:e|ing)|add(?:ing)? to|long|short|"
    r"open(?:ing)? an?)(?: [\w&.-]+){0,2} positions?\b|"
    r"\bmy (?:[\w&.-]+ )?positions?\b(?! (?:is|was|as)\b)|"
    r"\bpositions? (?:siz\w+|in (?!the\b|this\b|your\b|an?\b))|"
    r"\bre-?balanc\w*|\bportfolio (?:value|allocation|returns?|weight\w*)|\border (?:form|ticket|window|pad)\b",
    re.IGNORECASE)
_JOB_OR_SHARES = re.compile(r"\b(?:positions?|portfolio)\b", re.IGNORECASE)


def held_position(text: str) -> bool:
    """Is this about a position in shares (closing it, its size, an order form), not one at work?"""
    return bool(_HELD.search(text or ""))


def trading_at_work(text: str) -> bool:
    """trading(), for words about a job application: "the Analyst position" and "portfolio link" aren't shares there.
    A position that is held or closed still is, and so is every other word about trading."""
    return held_position(text) or trading(_JOB_OR_SHARES.sub(" ", text or ""))


def trade_label(label: str, role: str = "AXButton", in_list: bool = False, context: bool = False) -> bool:
    """Does clicking this button place a trade? Sell, Square off, Redeem, Start SIP anywhere; Buy, Place order
    and Confirm too in a trading context. He never clicks those: he hands over."""
    low = " ".join((label or "").lower().split())
    if not low or not is_control(low, role, in_list):
        return False
    return bool(_TRADE_BUTTON.search(low) or (context and _TRADE_IN_CONTEXT.search(low)))


# UPI payments and mandates (AutoPay, e-mandate, NACH): he never approves one, in any mode and even with your
# yes. A collect request that asks you to "Pay" or "Approve" is how most UPI fraud works, and receiving money
# never needs one (RBI). He gets it ready; you press it, and type your UPI PIN, yourself. These buttons are UPI
# approvals anywhere; Pay, Approve, Accept, Confirm and Proceed too in a UPI context (a UPI app or page in front,
# or a task or step about UPI, AutoPay or a mandate).
UPI = "approve a UPI payment or mandate"
_UPI_BUTTON = re.compile(
    r"\b(?:approve (?:the |this )?(?:upi )?(?:e-?mandate|mandate|auto-?pay|collect request|payment request)|"
    r"(?:accept|authori[sz]e|confirm|register|create|set ?up|enable|activate|start) (?:the |this |an? )?(?:upi )?"
    r"(?:e-?mandate|mandate|auto-?pay|nach)|pay (?:via|with|using|through|by) (?:upi|bhim)|"
    r"(?:swipe|slide) to pay|verify (?:and|&) pay|pay (?:to )?(?:upi id|vpa))\b|"
    r"मैंडेट|मँडेट|मेंडेट|ऑटोपे|ऑटो पे",
    re.IGNORECASE,
)
_UPI_IN_CONTEXT = re.compile(
    r"\b(?:pay|approve|accept|authori[sz]e|confirm|proceed)\b|भुगतान कर|पे कर|स्वीकृत कर|मंज़ूर कर|मंजूर कर|"
    r"अनुमोदन|स्वीकार कर|स्वीकारा|पैसे भरा|पेमेंट कर|पैसे द्या",
    re.IGNORECASE,
)
_UPI_WORDS = re.compile(
    r"\b(?:upi|vpa|bhim|auto-?pay|e-?mandate|mandates?|nach|collect requests?|payment requests?|google pay|gpay|"
    r"phone ?pe|paytm(?! money)|mobikwik|amazon pay|whatsapp pay|cred pay)\b|यूपीआई|यूपीआय|ऑटोपे|मैंडेट|मँडेट|"
    r"मेंडेट|फोनपे|पेटीएम",
    re.IGNORECASE,
)
UPI_APPS = ("google pay", "gpay", "phonepe", "paytm", "bhim", "mobikwik", "amazon pay", "cred", "navi upi",
            "super.money", "pop upi", "npci")
_UPI_STEP = re.compile(r"\b(?:approv\w*|authori[sz]\w*|pay(?:ing)?|accept\w*|confirm\w*)\b|भुगतान|मंज़ूर|मंजूर|"
                       r"स्वीकार", re.IGNORECASE)


def upi(*texts: str, app: str = "") -> bool:
    """Is this about a UPI payment or a mandate: a UPI app or page in front, or words about it?"""
    names = (app or "").lower()
    if "paytm money" in names:
        return False  # a broker: trades
    return any(n in names for n in UPI_APPS) or any(_UPI_WORDS.search(t or "") for t in texts)


def upi_label(label: str, role: str = "AXButton", in_list: bool = False, context: bool = False) -> bool:
    """Does clicking this approve a UPI payment or a mandate? Approve mandate, Set up AutoPay, Pay via UPI
    anywhere; Pay, Approve, Accept, Confirm and Proceed too in a UPI context. He never clicks those."""
    low = " ".join((label or "").lower().split())
    if not low or not is_control(low, role, in_list) or _REFUSES.match(low):
        return False
    return bool(_UPI_BUTTON.search(low) or (context and _UPI_IN_CONTEXT.search(low)))


def upi_step(text: str) -> bool:
    """In a UPI context, does this step say it pays, approves, accepts or confirms (so a button he can't read
    may be the one that does)?"""
    return bool(_UPI_STEP.search(text or ""))


# Accounts: he never makes one for you, in any mode and even with your yes (the terms, your password and the
# code they send are yours). He may fill a sign-up form in, apart from the password; you press Create account.
# A link that says Sign up only opens the form, so it's fine.
ACCOUNTS = "create an account"
_ACCOUNT_BUTTON = re.compile(
    r"\b(?:create (?:an |a |my |your |new |a new )?(?:\w+ )?(?:account|id)|sign ?up(?: (?:now|free|for free|"
    r"with [\w.]+))?|sign me up|register(?: (?:now|free|for free|me|account))?|join (?:for )?free|"
    r"open (?:an |a |my )?(?:free |new )?(?:\w+ )?account|get (?:a |my |your )?free account|"
    r"account bana\w*)\b|खाता (?:बनाएँ|बनाएं|बनाइए|बनाओ|खोलें)|अकाउंट (?:बनाएँ|बनाएं|बनाओ|बनाइए|तयार करा|उघडा)|"
    r"साइन ?अप|रजिस्टर (?:करें|करा|करो|कीजिए)|पंजीकरण करें|पंजीयन करें|नोंदणी करा|खाते (?:तयार करा|उघडा)",
    re.IGNORECASE,
)


def account_stop(label: str, role: str = "AXButton", in_list: bool = False) -> bool:
    """Does this button create an account (Create account, Sign up, Register)? He never clicks those."""
    low = " ".join((label or "").lower().split())
    if not low or role == "AXLink" or not is_control(low, role, in_list) or _REFUSES.match(low):
        return False
    return bool(_ACCOUNT_BUTTON.search(low))


# CAPTCHAs and "I'm not a robot" checks: his to leave alone, yours to solve. He never clicks one or types its
# answer, and never tries to get round one: he hands you the screen and carries on when you say so.
CAPTCHAS = "solve a CAPTCHA"
_CAPTCHA = re.compile(
    r"\b(?:i'?m not a robot|i am not a robot|not a robot|i'?m (?:a )?human|i am (?:a )?human|"
    r"(?:verify|confirm|prove) (?:that )?you(?:'re| are) (?:a )?human|are you (?:a )?(?:robot|human)|"
    r"(?:re|h)?captcha|press (?:and|&) hold|human verification|start puzzle)\b|"
    r"कैप्चा|कॅप्चा|रोबोट नहीं|रोबोट नाही",
    re.IGNORECASE,
)


def captcha_label(label: str) -> bool:
    """Is this a CAPTCHA or an "I'm not a robot" check (its checkbox, its button, or its frame)?"""
    return bool(_CAPTCHA.search(" ".join((label or "").lower().split())))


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
    """Do these words (what he says, his question, what he'd type) mean spending money?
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


# Apps where what's on screen is mostly written by someone else: web pages, mail, messages, PDFs. Once he
# has looked at one, a Send, Post or Share may be what that text told him to do, so Full access asks first.
# Personal and money details typed into a web page: he asks first, naming what goes where, once per page per
# task, in every mode (Q11). A phishing page's harm is done when your details go in, before any Submit.
BROWSERS = ("safari", "chrome", "chromium", "firefox", "arc", "edge", "brave", "opera", "vivaldi", "orion",
            "duckduckgo", "comet", "atlas", "zen")
PHONE, EMAIL, ADDRESS, BIRTH, UPI_ID, AMOUNT, BANK = ("a phone number", "an email address", "your address",
                                                      "your date of birth", "a UPI ID", "an amount", "bank details")
_DETAIL_FIELDS = [
    (re.compile(r"\b(?:upi id|upi address|vpa)\b|यूपीआई आईडी", re.IGNORECASE), UPI_ID),
    (re.compile(r"\b(?:phone|mobile|cell(?:phone)?|whatsapp number|contact number)\b|मोबाइल|मोबाईल|फ़ोन|फोन",
                re.IGNORECASE), PHONE),
    (re.compile(r"\b(?:e-?mail)\b|ईमेल|ई-मेल", re.IGNORECASE), EMAIL),
    (re.compile(r"\b(?:date of birth|birth ?date|dob|birthday)\b|जन्म", re.IGNORECASE), BIRTH),
    (re.compile(r"\b(?:address|street|flat|house (?:no|number)|landmark|pin ?code|pincode|zip|postcode|post code)\b|"
                r"पता|पत्ता", re.IGNORECASE), ADDRESS),
    (re.compile(r"\b(?:amount|how much)\b|राशि|रकम|रक्कम", re.IGNORECASE), AMOUNT),
    (re.compile(r"\b(?:account (?:number|holder)|bank account|ifsc)\b|खाता संख्या|खाते क्रमांक", re.IGNORECASE), BANK),
]
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_UPI_HANDLE = re.compile(r"\b[\w.-]{2,}@[a-z]{2,}\b(?!\.)", re.IGNORECASE)
_PHONE = re.compile(r"(?<![\d+])(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)|(?<!\d)\+\d{1,3}[\s-]?\d(?:[\s-]?\d){7,12}(?!\d)")


def browser(app: str) -> bool:
    return _app_is(app, BROWSERS)


def details_risk(text: str, label: str = "") -> str | None:
    """What personal or money detail this is ("a phone number"), by the field's label or the text itself; None
    for anything else (a search, a message, a name)."""
    if not (text or "").strip():
        return None
    for pattern, what in _DETAIL_FIELDS:
        if pattern.search(label or ""):
            return what
    if _EMAIL.search(text):
        return EMAIL
    if _UPI_HANDLE.search(text):
        return UPI_ID
    if _PHONE.search(text):
        return PHONE
    return None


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
    """Is what this app shows mostly written by someone else? An unknown app ("") counts: he can't tell."""
    return not (app or "").strip() or _app_is(app, READING_APPS)


# #8: a plan from your own words, made before he reads anyone else's. Once he has read a page, a mail or a
# chat, an action of a kind your request didn't ask for gets a question, in every mode, Full access included.
REMOVES = "delete or remove it"
_SCOPE = {
    "send": re.compile(r"\b(?:send|mail|e-?mail|message|reply|forward|post|share|tweet|text|dm|whatsapp|invite|"
                       r"bhej\w*|bhejo|tell (?!me\b|us\b)\w+|let \w+ know|remind \w+|wish \w+|inform\w*|"
                       r"ko (?:bata|bol|keh|kah)\w*)\b|भेज|पाठव|शेअर|शेयर|को (?:बता|बोल|कह)|ला सांग", re.IGNORECASE),
    "buy": re.compile(r"\b(?:buy|order|pay|purchase|subscribe|book|checkout|donate|recharge|kharid\w*)\b|खरीद|"
                      r"विकत|ऑर्डर|पेमेंट|भुगतान", re.IGNORECASE),
    "delete": re.compile(r"\b(?:delete|remove|trash|bin|clean(?:ing)? ?up|clear|erase|empty|discard|uninstall|"
                         r"unsubscribe|hata\w*|mita\w*)\b|हटा|डिलीट|डिलिट|मिटा|काढून टाक", re.IGNORECASE),
    "write": re.compile(r"\b(?:write|type|fill|enter|reply|draft|compose|note|search|look up|find|rename|add|edit|"
                        r"change|set|put|paste|comment|caption|title|name|sign\w* (?:\w+ )?(?:in|up)|log\w* (?:\w+ )?in|"
                        r"log ?in|register|apply|form|account|profile|book|"
                        r"likh\w*|bhar\w*|search\w*)\b|लिख|टाइप|भर|लिह|शोध|खोज|ढूंढ|ढूँढ|नाव", re.IGNORECASE),
}
_PLACE = re.compile(r"(?:https?://)?((?:localhost|127\.0\.0\.1|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,})(?::\d+)?"
                    r"(?:/[^\s?#'\"“”]*)?)(\?[^\s#'\"“”]*)?", re.IGNORECASE)


def scope(task: str) -> set[str]:
    """The kinds of action your request asks for: send, buy, delete, write."""
    return {kind for kind, pattern in _SCOPE.items() if pattern.search(task or "")}


def places(text: str) -> set[str]:
    """The web addresses in a text, as host and path ("localhost:8765/deal", "amazon.in/s")."""
    return {m.group(1).lower().rstrip("/.,").removeprefix("www.") for m in _PLACE.finditer(text or "")}


def off_plan_url(url: str, task: str, before: set[str]) -> bool:
    """After he has read others' words: is opening this address something your request didn't ask for? Any
    address with data in it (a query) that your words don't have, and any address that's neither in your words
    nor one he opened before reading (`before`): that's how a page gets him to send your data somewhere."""
    m = _PLACE.search(url or "")
    if not m:
        return True
    where = m.group(1).lower().rstrip("/.,").removeprefix("www.")
    query = m.group(2) or ""
    if len(query) > 1 and query.lower() not in (task or "").lower():
        from urllib.parse import parse_qsl

        values = " ".join(v for _, v in parse_qsl(query[1:]))
        if not values or not own_words(values, task):
            return True
    allowed = places(task) | before
    host = where.split("/")[0]
    return not any(where == a or where.startswith(a + "/") or (a == host) for a in allowed)


def own_words(text: str, task: str) -> bool:
    """Is text he'd type made of your words (most of them in the request)?"""
    words = re.findall(r"[\w\u0900-\u097f@.]+", (text or "").lower())
    if not words:
        return True
    mine = set(re.findall(r"[\w\u0900-\u097f@.]+", (task or "").lower()))
    return sum(w in mine for w in words) >= max(1, round(len(words) * 0.6))


# Never captured (#8): a password manager, or a banking page or app. He hands you the screen instead.
PRIVATE_APPS = ("1password", "bitwarden", "lastpass", "dashlane", "keeper", "enpass", "keepassxc", "keepass",
                "nordpass", "proton pass", "passwords", "keychain access", "authy", "authenticator",
                "yono", "imobile", "hdfc bank", "icici", "axis mobile", "kotak", "idfc first", "indusind",
                "bob world", "pnb one", "iob", "canara", "union bank", "federal bank", "yes bank", "au bank",
                "netbanking")
_BANKING_PAGE = re.compile(r"net ?banking|internet banking|online banking|retail banking|corporate banking|"
                           r"\bbank(?:ing)?\b.{0,30}\b(?:log ?in|sign ?in|login)\b|\b(?:log ?in|sign ?in|login)\b.{0,30}"
                           r"\bbank(?:ing)?\b|नेट ?बैंकिंग|इंटरनेट बैंकिंग|नेट ?बँकिंग|password manager|"
                           r"vault\b.{0,20}(?:1password|bitwarden|lastpass)", re.IGNORECASE)
PASSWORD_MANAGER, BANKING = "your password manager", "a banking page"


def private_screen(app: str, title: str = "") -> str:
    """What's private about the screen in front (he never looks at it), or ""."""
    if _app_is(app, PRIVATE_APPS[:16]):
        return PASSWORD_MANAGER
    if _app_is(app, PRIVATE_APPS[16:]) or _BANKING_PAGE.search(title or ""):
        return BANKING
    return ""


def full_here(app: str, allowed: str) -> bool:
    """With Settings > Full access only in, is Full access on in this app? An empty list means everywhere."""
    names = tuple(n.strip().lower() for n in re.split(r"[,;\n]", allowed or "") if n.strip())
    return not names or _app_is(app, names) or any((app or "").strip().lower().startswith(n) for n in names)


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


def mask_aadhaar(text: str) -> str:
    """Every Aadhaar number in the text in UIDAI's masked form, XXXX XXXX 1234: only the last four kept (#23)."""
    def masked(m: re.Match) -> str:
        return "XXXX XXXX " + re.sub(r"\D", "", m.group())[-4:]

    text = _AADHAAR_WHOLE.sub(masked, text)  # written 1234 5678 9012, and not part of a longer number
    return _AADHAAR_RUN.sub(lambda m: masked(m) if verhoeff_ok(m.group()) else m.group(), text)


# Three groups of four and nothing more: a card number (4111 1111 1111 1111) is never mistaken for one
_AADHAAR_WHOLE = re.compile(r"(?<!\d)(?<!\d[ -])\d{4}[ -]\d{4}[ -]\d{4}(?![ -]?\d)")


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


# ---- fields he never types into -----------------------------------------------------------

# A field's label (its title, placeholder or the label beside it). "PIN code" and "Pincode" are where you
# live; "Coupon code" and "Promo code" are fine too.
CAPTCHA_FIELD = "it's a CAPTCHA"  # not refused like a password: he hands you the screen to solve it
_SECRET_FIELDS = [
    (re.compile(r"\b(?:password|passcode|pass code|passphrase)\b|पासवर्ड|पासकोड|संकेतशब्द|गुप्त शब्द",
                re.IGNORECASE), "it's a password field"),
    (re.compile(r"\b(?:otp|one[- ]time|verification code|security code|auth(?:entication)? code|2fa|two[- ]factor|"
                r"authenticator|confirmation code|login code|sign[- ]in code)\b|ओटीपी|सत्यापन कोड|पडताळणी कोड",
                re.IGNORECASE), "it's a one-time code field"),
    (re.compile(r"\b(?:cvv\d?|cvc\d?|csc|card verification|card security)\b", re.IGNORECASE),
     "it's a card security code field"),
    (re.compile(r"\b(?:re|h)?captcha\b|characters? (?:you see|shown|in the (?:image|picture|box))|"
                r"(?:text|code|letters|word) (?:you see|shown|in the (?:image|picture|box))|"
                r"type (?:the|these) (?:characters|letters)|enter (?:the )?(?:characters|letters)|"
                r"कैप्चा|कॅप्चा|चित्र में दिख|चित्रातील", re.IGNORECASE), CAPTCHA_FIELD),
    (re.compile(r"\b(?:m|upi |atm |card |t-?|transaction |secure )?pin\b(?!\s*-?\s*code)|\bmpin\b|"
                r"यूपीआई पिन|एमपिन|पिन(?! कोड)", re.IGNORECASE), "it's a PIN field"),
]


def field_risk(label: str = "", secure: bool = False) -> str | None:
    """Why he must not type into a field with this label (or a password field: secure), or None."""
    if secure:
        return "it's a password field"
    for pattern, why in _SECRET_FIELDS:
        if pattern.search(label or ""):
            return why
    return None


def said_secret(said: str) -> str | None:
    """He says he is typing a password, an OTP, a PIN or a CVV: why what he types then is refused."""
    why = field_risk(said)
    return why.replace("it's a ", "it's for a ").replace(" field", "") if why else None
