"""Modes (#24): what you're busy with, so he answers for it: Job hunt, Study, Game dev, or one of your own.

A mode is a name and a few lines on how to help, added to what the brain is told. It changes no permission and no
setting. What he was asked to remember for a project with the mode's name comes along with it (memory.py, #12).
Switch by voice ("study mode", "switch to job hunt mode", "normal mode"), in Settings > Mode, or in a terminal
(`skipper modes`). Your own are in ~/.skipper/modes.json.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

BUILT_IN = {
    "Job hunt": "They are looking for a job. Help with r\u00e9sum\u00e9s, cover letters, interview practice and keeping track of "
                "applications. When they practise, ask one question at a time and give honest feedback. Never invent "
                "experience they don't have.",
    "Study": "They are studying. Explain step by step in simple words with one short example, then check that it "
             "landed with a quick question. For homework, guide them to the answer before giving it, unless they ask "
             "for it straight.",
    "Game dev": "They are making a game. Be practical: name the engine's own menus and terms, keep code short and "
                "complete, and say how to test a change. Ask which engine and version when it matters and you don't "
                "know.",
}
# Other ways to say the built-in ones, as _normalize leaves them
_ALSO = {
    "Job hunt": ("job hunting", "job search", "naukri", "जॉब हंट", "नौकरी", "नोकरी"),
    "Study": ("studying", "padhai", "abhyas", "स्टडी", "पढ़ाई", "पढाई", "अभ्यास"),
    "Game dev": ("game development", "gamedev", "गेम डेव"),
}
MAX_MODES, MAX_LINES = 20, 1500
_NAME = re.compile(r"^[^\W_][\w &+-]{0,29}$")
_TAKEN = {"dark", "light", "private", "focus", "normal", "full screen", "airplane", "low power", "default", "guide", "live", "off",
          "on", "none", "no"}  # these already mean something


class ModeError(ValueError):
    """Short enough to say out loud."""


class Modes:
    def __init__(self, home: Path) -> None:
        self.path = Path(home) / "modes.json"

    def own(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(k): str(v)[:MAX_LINES] for k, v in data.items() if _NAME.match(str(k)) and str(v).strip()}
        except (OSError, ValueError, AttributeError):
            return {}

    def all(self) -> dict[str, str]:
        return {**BUILT_IN, **self.own()}

    def _save(self, modes: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(modes, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def set(self, name: str, lines: str) -> str:
        """Make a mode, or change what one says (a built-in one too). Returns its name."""
        name = re.sub(r"\s+mode$", "", " ".join(name.split()), flags=re.I)
        if not _NAME.match(name) or name.lower() in _TAKEN:
            raise ModeError("give the mode another name: up to 30 letters, such as Exam prep")
        if not lines.strip():
            raise ModeError("say how he should help in that mode")
        own = self.own()
        name = self.find(name) or name
        if name not in own and len(own) >= MAX_MODES:
            raise ModeError(f"you have {MAX_MODES} modes already: remove one first")
        self._save({**own, name: lines.strip()[:MAX_LINES]})
        return name

    def remove(self, name: str) -> bool:
        """Take away one of yours (a built-in one goes back to what it said)."""
        own, found = self.own(), self.find(name)
        if found not in own:
            return False
        del own[found]
        self._save(own)
        return True

    def find(self, name: str) -> str:
        """The mode with this name, however it's written; "" when there's none."""
        low = " ".join((name or "").lower().split())
        for known in self.all():
            if low == known.lower() or low in _ALSO.get(known, ()):
                return known
        return ""

    def lines(self, name: str) -> str:
        """What the brain is told in this mode."""
        found = self.find(name)
        return self.all()[found] if found else ""


_M = r"(?:mode|मोड)"
_ON = r"(?:on|chalu|chaalu|start|shuru|चालू|शुरू|सुरू|ऑन)"
_OFF = r"(?:off|band|bandh|बंद|ऑफ)"
_DO = r"(?: ?(?:karo|kar do|kar|kara|करो|कर दो|कर|करा))?"
_SWITCH = re.compile(rf"^(?:(?:switch|change|go|move)(?: back)? (?:to|into) |(?:turn on|start|use|enter|set) )?(?:the |my )?(?P<name>.+?) {_M}"
                     rf"(?: {_ON}{_DO}| (?:karo|kar do|करो|कर दो))?$")
_LEAVE = re.compile(rf"^(?:turn off|leave|exit|end|stop|quit|close) (?:the |my )?(?:(?P<a>.+?) )?{_M}$"
                    rf"|^(?:(?P<b>.+?) )?{_M} {_OFF}{_DO}$"
                    rf"|^(?:(?:switch|change|go)(?: back)? to |back to )?(?:normal|default|no|नॉर्मल) {_M}(?: {_ON}{_DO})?$")
_WHICH = re.compile(rf"^(?:which|what) {_M} (?:are you in|is (?:it|on)|am i in|are we in)$|^(?:abhi )?(?:kaunsa|konta) {_M}(?: (?:on )?(?:hai|aahe))?$"
                    rf"|^(?:अभी )?कौन सा {_M}(?: (?:चालू )?है)?$|^(?:आता )?(?:कोणता|कुठला) {_M}(?: (?:चालू )?आहे)?$")


def asks_mode(text: str, modes: Modes, wake_word: str = "rohit") -> str | None:
    """The mode you ask for by name, "" for none ("normal mode"), "?" for which one is on, None when it's about
    something else ("dark mode on", "what's a study mode?")."""
    from .instant import _normalize

    t = _normalize(text, wake_word)
    if len(t) > 80:
        return None
    if _WHICH.match(t):
        return "?"
    if m := _LEAVE.match(t):
        name = m.group("a") or m.group("b")
        return "" if name is None or modes.find(name) else None
    if m := _SWITCH.match(t):
        return modes.find(m.group("name")) or None
    return None
