"""Help at the right moment (#16): one next step, offered when a task ends and never while you're idle.

The brain may end a reply with `>> suggest <kind> | <request>`: something you'd likely ask next (a reminder for
the bill it just downloaded, filing what it saved). SKIPPER keeps it until the whole task is over, then shows
that request, word for word, on a card with Do it, Not now and Never for this: in the panel when it's open, or in
the pill under the notch. Do it sends the request as if you'd typed it, so every usual rule and question still
applies. Settings > Suggestions is the dial: Quiet (never), Now and then (the default: at most one every 20
minutes and four a day) or Chatty (after any task that has one).

It never offers to pay, buy, send, post, delete, install or sign in, nor anything with a password, a code or a
number that looks like a card or an ID (a reminder may still mention a bill). Nothing after a routine or a task
Claude Code sent (you may not be there), after you stopped him, or after a screen task that didn't finish.
"Never for this" turns that kind off for good (`skipper suggestions reset` brings it back); three Not nows in a
row rest it for a week. A card nobody answers goes after SHOW_S and counts as neither. Kept in
~/.skipper/suggestions.json, on this Mac.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .screen.safety import money_risk, text_risk

LEVELS = ("off", "some", "often")  # Quiet, Now and then, Chatty
GAP_MIN = {"some": 20, "often": 0}  # minutes between two cards
DAY_MAX = {"some": 4, "often": 20}  # cards a day
PAUSE_AFTER = 3  # "Not now" this many times in a row: that kind rests
REST_DAYS = 7
MAX_LEN = 70  # the whole request must fit on the card: what you see is exactly what Do it runs
SHOW_S = 45.0  # a card nobody answers goes after this long

# Never, whatever it's about: these need you, or can't be taken back
_NEVER = re.compile(
    r"\b(?:passwords?|passcodes?|otp|pins?|cvv|one[- ]time code|log ?in|sign ?(?:in|up)|install\w*|uninstall\w*|"
    r"terminal|sudo|command line|settings?|permissions?|anydesk|teamviewer|quick ?support|remote access)\b|"
    r"पासवर्ड|ओटीपी|पिन\b|इंस्टॉल|सेटिंग",
    re.IGNORECASE)
# Not as the thing to do (a reminder may mention them: "remind me to pay the bill on the 5th")
_HANDS_OFF = re.compile(
    r"\b(?:send|sends|sending|forward|post|posting|publish|tweet|share|sharing|upload|delete|deleting|"
    r"erase|remove|trash|empty|submit|apply|book|transfer|withdraw|bhej\w*|hata\w*|mita\w*)\b|"
    r"भेज|भुगतान|पैसे|खरीद|डिलीट|हटा|मिटा|पाठव|खरेदी|विकत|काढून टाक|सबमिट",
    re.IGNORECASE)
_JUST_A_NOTE = re.compile(
    r"^\s*(?:remind me|set a reminder|add a reminder|reminder|make a note|note down|add (?:it|this|that|an event|a "
    r"meeting) to (?:my )?calendar|yaad dila|याद दिला|रिमाइंड|आठवण)", re.IGNORECASE)


def parse(arg: str) -> tuple[str, str]:
    """`reminder | Remind me tomorrow at 10 to call the bank` -> ("reminder", "Remind me ..."). No kind: "other"."""
    kind, bar, request = (arg or "").partition("|")
    if not bar:
        kind, request = "", kind
    return clean_kind(kind), " ".join(request.split())


def clean_kind(kind: str) -> str:
    return re.sub(r"[^a-z]", "", (kind or "").lower())[:20] or "other"


def refused(request: str) -> str:
    """Why this request may not be offered, or ""."""
    if not request.strip():
        return "nothing to offer"
    if "\n" in request or len(request) > MAX_LEN:
        return "too long for the card"
    risk = text_risk(request)
    if risk:
        return risk
    if _NEVER.search(request):
        return "it needs you (a password, a code, an install or a setting)"
    if not _JUST_A_NOTE.search(request) and (_HANDS_OFF.search(request) or money_risk(request, prices=False)):
        return "it would pay, send or delete something"
    return ""


class Suggestions:
    def __init__(self, home: Path) -> None:
        self.path = Path(home) / "suggestions.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        return {"never": list(data.get("never") or []), "kinds": dict(data.get("kinds") or {}),
                "shown": list(data.get("shown") or [])}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def offer(self, kind: str, request: str, level: str, now: datetime) -> tuple[str, str]:
        """At the end of a task: (the request to show, "") or ("", why not)."""
        level = (level or "some").lower()
        if level not in LEVELS:
            level = "some"
        if level == "off":
            return "", "Settings > Suggestions is Quiet"
        kind, request = clean_kind(kind), " ".join((request or "").split())
        why = refused(request)
        if why:
            return "", why
        data = self._load()
        if kind in data["never"]:
            return "", f"you said never for {kind}"
        rest = (data["kinds"].get(kind) or {}).get("rest_until", "")
        if rest and now.strftime("%Y-%m-%d") < rest:
            return "", f"{kind} rests after {PAUSE_AFTER} not nows"
        today = []
        for stamp in data["shown"]:
            try:
                t = datetime.fromisoformat(stamp)
            except (TypeError, ValueError):
                continue
            if t.date() == now.date():
                today.append(t)
        if len(today) >= DAY_MAX[level]:
            return "", "enough for today"
        if today and (now - max(today)).total_seconds() < GAP_MIN[level] * 60:
            return "", "one came a moment ago"
        data["shown"] = [t.isoformat(timespec="seconds") for t in today] + [now.isoformat(timespec="seconds")]
        self._save(data)
        return request, ""

    def answer(self, kind: str, choice: str, now: datetime) -> bool:
        """Do it, Not now or Never for this. True when that rested or turned off the kind."""
        kind = clean_kind(kind)
        data = self._load()
        entry = dict(data["kinds"].get(kind) or {})
        changed = False
        if choice == "never":
            if kind not in data["never"]:
                data["never"].append(kind)
            changed = True
        elif choice == "not now":
            entry["no"] = int(entry.get("no", 0)) + 1
            if entry["no"] >= PAUSE_AFTER:
                entry = {"no": 0, "rest_until": (now + timedelta(days=REST_DAYS)).strftime("%Y-%m-%d")}
                changed = True
        else:  # do it
            entry["no"] = 0
        data["kinds"][kind] = entry
        self._save(data)
        return changed

    def turned_off(self, now: datetime) -> tuple[list[str], dict[str, str]]:
        """For `skipper suggestions`: the kinds you said never to, and those resting (until when)."""
        data = self._load()
        today = now.strftime("%Y-%m-%d")
        resting = {k: v["rest_until"] for k, v in data["kinds"].items()
                   if isinstance(v, dict) and v.get("rest_until", "") > today}
        return data["never"], resting

    def reset(self) -> int:
        """Bring every kind back. How many were off or resting."""
        never, resting = self.turned_off(datetime.now())
        try:
            self.path.unlink()
        except OSError:
            pass
        return len(set(never) | set(resting))
