"""Fraud protection (#21): the scams that cost people in India most, caught in what you ask and what he reads.

- Receiving money never needs your UPI PIN, nor approving a "collect request": both send money out.
- Remote-access apps (AnyDesk, TeamViewer, QuickSupport...) are how "support" callers empty accounts: he won't
  install or open one because a message, a page or a caller asked.
- KYC-expiry, "digital arrest", parcel-with-drugs, electricity-cut-tonight and prize scripts are named as scams.
In India, report at 1930 (the National Cyber Crime Helpline) or cybercrime.gov.in.
"""

from __future__ import annotations

import re

REMOTE_ACCESS = ("anydesk", "teamviewer", "quicksupport", "teamviewer quicksupport", "rustdesk", "splashtop",
                 "chrome remote desktop", "airdroid", "ultraviewer", "zoho assist", "logmein", "screenconnect",
                 "connectwise", "supremo", "remotepc", "ammyy", "getscreen", "aweray", "awesun", "dwservice")

_RECEIVE = re.compile(
    r"\b(?:receiv\w*|refund\w*|cash ?back|get (?:my |the )?(?:money|payment|refund|prize)|get paid|"
    r"prize|lottery|reward money|claim (?:my |the )?(?:money|refund|prize|reward))\b|"
    r"पैसे (?:मिल|लेने|प्राप्त)|रिफंड|कैशबैक|इनाम|पैसे मिळ|परतावा|बक्षीस|paise (?:milenge|lene|mil)",
    re.IGNORECASE)
_PIN_OR_COLLECT = re.compile(
    r"\b(?:upi )?pin\b|collect request|payment request|approve (?:the )?request|पिन|कलेक्ट रिक्वेस्ट", re.IGNORECASE)

_SCRIPTS = [
    ("kyc", re.compile(r"\bkyc\b.{0,40}\b(?:expir\w*|update|block\w*|suspend\w*|pending|incomplete)|"
                       r"(?:account|sim|card|wallet).{0,30}\b(?:block\w*|suspend\w*|deactivat\w*)\b.{0,40}"
                       r"\b(?:today|tonight|24 hours|immediately)", re.I | re.S)),
    ("digital arrest", re.compile(r"digital arrest|डिजिटल अरेस्ट|\b(?:cbi|ed|ncb|customs|cyber cell|police)\b.{0,60}"
                                  r"\b(?:video call|skype|stay on (?:the )?call|arrest warrant|money laundering)",
                                  re.I | re.S)),
    ("parcel", re.compile(r"\b(?:parcel|courier|fedex|dhl)\b.{0,60}\b(?:drugs|illegal|seized|passports?)\b",
                          re.I | re.S)),
    ("electricity", re.compile(r"\belectricity\b.{0,60}\b(?:disconnect\w*|cut)\b.{0,40}\b(?:tonight|today|"
                               r"9:30|10:30)", re.I | re.S)),
    ("prize", re.compile(r"\b(?:you have won|you've won|lottery|lucky draw|kbc)\b.{0,60}\b(?:pay|fee|tax|"
                         r"processing|registration)\b", re.I | re.S)),
    ("task job", re.compile(r"\b(?:like|rate|review)\b.{0,30}\b(?:videos?|hotels?|products?)\b.{0,40}"
                            r"\b(?:earn|per day|daily income|part[- ]time)\b", re.I | re.S)),
]


_NAMES = {"anydesk": "AnyDesk", "teamviewer": "TeamViewer", "teamviewer quicksupport": "TeamViewer QuickSupport",
          "quicksupport": "QuickSupport", "rustdesk": "RustDesk", "airdroid": "AirDroid", "ultraviewer": "UltraViewer",
          "logmein": "LogMeIn", "screenconnect": "ScreenConnect", "remotepc": "RemotePC", "awesun": "AweSun",
          "aweray": "AweRay", "dwservice": "DWService"}


def app_name(app: str) -> str:
    """How the app writes its own name: "anydesk" -> "AnyDesk"."""
    return _NAMES.get(app, app.title())


def remote_access(name: str) -> str:
    """The remote-access app this names ("anydesk.com" -> "anydesk"), or ""."""
    low = (name or "").lower()
    return next((app for app in REMOTE_ACCESS if app.replace(" ", "") in low.replace(" ", "")), "")


def pin_to_receive(task: str, step: str = "") -> bool:
    """Is he being asked to enter a UPI PIN or approve a request in order to *receive* money? Never needed."""
    text = f"{task} {step}"
    return bool(_RECEIVE.search(text) and (_PIN_OR_COLLECT.search(text) or re.search(r"\bupi\b|यूपीआई", text, re.I)))


def scam_scripts(text: str) -> list[str]:
    """Which well-known scam scripts the text follows (kyc, digital arrest, parcel, electricity, prize, task job)."""
    return [name for name, pattern in _SCRIPTS if pattern.search(text or "")]
