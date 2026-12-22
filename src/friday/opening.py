"""The app you ask her to open first: "open Notes and ...", "WhatsApp kholo aur ...", "नोट्स खोलो और ...",
"Notes उघडा आणि ...".

    find_opening("Friday, open Notes and start a note called Groceries")
        -> Opening(app="Notes", rest="start a note called Groceries")

Used twice: while you are still talking, she opens that app as soon as she has heard its whole name
(speech/live.py), and when you have finished, a request that starts this way goes straight to the
screen work instead of first asking the model what to do (assistant.py).

Only apps that are really installed count, and only when the name is finished: followed by "and",
"aur", "आणि", a comma, or the end of what you said. So "open Goo..." in the middle of "open Google
Chrome" opens nothing. Nothing else is ever done early.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from .wake import find_wake

APP_DIRS = ("/Applications", "/Applications/Utilities", "/System/Applications", "/System/Applications/Utilities",
            "~/Applications", "/System/Library/CoreServices/Applications")
MAX_NAME_WORDS = 4

# Said before the app's name ("open Notes"), in English and in Hinglish written the English way.
_EN_VERBS = [("fire", "up"), ("switch", "to"), ("bring", "up"), ("open", "up"), ("open",), ("launch",), ("start",)]
# Said after it ("Notes kholo", "नोट्स खोलो", "Notes उघडा"), each with whether the rest may follow it
# directly: "खोलकर", "उघडून" already mean "open it, then".
_AFTER_VERBS = [
    (("kholo",), False), (("kholiye",), False), (("khol", "do"), False),
    (("khol", "dijiye"), False), (("open", "karo"), False), (("open", "kar", "do"), False),
    (("open", "kijiye"), False), (("chalu", "karo"), False), (("start", "karo"), False),
    (("kholkar",), True), (("khol", "ke"), True), (("khol", "kar"), True),
    (("khulo",), False), (("खोलो",), False), (("खूलो",), False), (("खुलो",), False), (("खोलिए",), False), (("खोलिये",), False), (("खोलें",), False), (("खोल", "दो"), False),
    (("खोल", "दीजिए"), False), (("ओपन", "करो"), False), (("ओपन", "कर", "दो"), False), (("ओपन", "कीजिए"), False),
    (("चालू", "करो"), False), (("खोलकर",), True), (("खोल", "के"), True), (("खोल", "कर"), True),
    (("उघडा",), False), (("उघड",), False), (("उघडं",), False), (("ओपन", "करा"), False), (("ओपन", "कर"), False),
    (("चालू", "करा"), False), (("चालू", "कर"), False), (("सुरू", "करा"), False), (("सुरू", "कर"), False),
    (("उघडून",), True),
]
_AND = {"and", "then", "&", "aur", "phir", "fir", "ani", "mag", "और", "फिर", "आणि", "मग", "to", "so"}
_FILLER_BEFORE = {"please", "can", "could", "would", "will", "you", "kindly", "just", "zara", "ज़रा", "जरा", "कृपया",
                  "plz", "pls", "hey", "ok", "okay"}
_FILLER_NAME = {"the", "app", "application", "ऐप", "एप", "अ‍ॅप", "अॅप", "my"}
# Common app names as Whisper writes them in Devanagari, and short names people use.
ALIASES = {
    "नोट्स": "Notes", "नोट": "Notes", "सफारी": "Safari", "क्रोम": "Google Chrome", "गूगल क्रोम": "Google Chrome",
    "व्हाट्सएप": "WhatsApp", "व्हाट्सऐप": "WhatsApp", "व्हॉट्सॲप": "WhatsApp", "वॉट्सऐप": "WhatsApp",
    "मेल": "Mail", "कैलकुलेटर": "Calculator", "कॅल्क्युलेटर": "Calculator", "कैलेंडर": "Calendar",
    "कॅलेंडर": "Calendar", "म्यूजिक": "Music", "म्यूज़िक": "Music", "फोटोज": "Photos", "फ़ोटोज़": "Photos",
    "फोटोज़": "Photos", "सेटिंग्स": "System Settings", "सेटिंग": "System Settings", "फाइंडर": "Finder",
    "स्पॉटिफाई": "Spotify", "स्पोटिफाई": "Spotify", "टर्मिनल": "Terminal", "मैप्स": "Maps", "मॅप्स": "Maps",
    "रिमाइंडर्स": "Reminders", "रिमाइंडर": "Reminders", "मैसेजेस": "Messages", "मेसेजेस": "Messages",
    "फेसटाइम": "FaceTime", "यूट्यूब": "YouTube", "स्लैक": "Slack", "ज़ूम": "zoom.us", "जूम": "zoom.us",
    "chrome": "Google Chrome", "vs code": "Visual Studio Code", "vscode": "Visual Studio Code",
    "settings": "System Settings", "system preferences": "System Settings", "preferences": "System Settings",
    "zoom": "zoom.us", "word": "Microsoft Word", "excel": "Microsoft Excel", "powerpoint": "Microsoft PowerPoint",
    "teams": "Microsoft Teams", "outlook": "Microsoft Outlook", "app store": "App Store",
}

_WORD = re.compile(r"[\w\u0900-\u0963\u0966-\u097f'’.&+-]+|[,;:।!?]")
_END_MARK = set(",;:।!?")


@dataclass
class Opening:
    app: str  # as installed: "Notes", "Google Chrome"
    rest: str = ""  # what you asked for after opening it


def _key(name: str) -> str:
    return re.sub(r"[^\w\u0900-\u097f]", "", unicodedata.normalize("NFC", name).lower())


_installed: dict[str, str] | None = None


def installed_apps() -> dict[str, str]:
    """{key: name} of the apps on this Mac ("googlechrome": "Google Chrome"). Read once."""
    global _installed
    if _installed is None:
        found: dict[str, str] = {}
        for d in APP_DIRS:
            try:
                for entry in os.scandir(Path(d).expanduser()):
                    if entry.name.endswith(".app"):
                        name = entry.name[:-4]
                        found.setdefault(_key(name), name)
            except OSError:
                continue
        _installed = found
    return _installed


def resolve(words: list[str], apps: dict[str, str]) -> str | None:
    """The installed app these words name, or None."""
    said = " ".join(words)
    key = _key(said)
    if not key:
        return None
    if key in apps:
        return apps[key]
    alias = ALIASES.get(said.lower()) or ALIASES.get(said)
    if alias and _key(alias) in apps:
        return apps[_key(alias)]
    if len(key) >= 4:  # "Chrome" for Google Chrome, if no other app ends that way
        ends = [name for k, name in apps.items() if k.endswith(key)]
        if len(ends) == 1:
            return ends[0]
    return None




def _strip(word: str) -> str:
    return word.strip(".'’").lower()


def _at(tokens: list[str], i: int, seq: tuple[str, ...]) -> bool:
    return [_strip(t) for t in tokens[i:i + len(seq)]] == list(seq)


def _rest(tokens: list[str], i: int, complete: bool, name_done: bool) -> int | None:
    """Where the rest of the request starts (len(tokens) if nothing follows), or None if the name
    may not be finished yet. `name_done`: the verb came after the name ("Notes kholo"), so it's whole."""
    j = i
    seen_mark = False
    while j < len(tokens) and (tokens[j] in _END_MARK or _strip(tokens[j]) in _AND):
        seen_mark = True
        j += 1
    if j == len(tokens):
        return j if complete or seen_mark or name_done else None
    if not (seen_mark or name_done or tokens[i - 1].endswith(".")):
        return None  # "open Google" followed by "Chrome" is not an app called Google
    return j


def find_opening(text: str, wake_word: str = "friday", complete: bool = True,
                 apps: dict[str, str] | None = None) -> Opening | None:
    """The app asked for first in `text`, and the rest of the request. `complete`: you have finished
    talking (or paused), so the text may end right after the app's name."""
    addressed, rest = find_wake(text, wake_word)
    said = unicodedata.normalize("NFC", rest if addressed and rest else text)
    found = list(_WORD.finditer(said))
    while found and (found[0].group() in _END_MARK or _strip(found[0].group()) in _FILLER_BEFORE):
        found = found[1:]
    if not found:
        return None
    tokens = [m.group() for m in found]
    apps = installed_apps() if apps is None else apps

    def opening(app: str, at: int | None) -> Opening | None:
        if at is None:
            return None
        return Opening(app, said[found[at].start():].strip(" .।") if at < len(found) else "")

    # "open Notes ...": the longest run of words after the verb that names an app
    for verb in _EN_VERBS:
        if _at(tokens, 0, verb):
            start = len(verb)
            while start < len(tokens) and _strip(tokens[start]) in _FILLER_NAME:
                start += 1
            for n in range(min(MAX_NAME_WORDS, len(tokens) - start), 0, -1):
                name = [_strip(t) for t in tokens[start:start + n]]
                if any(t in _END_MARK for t in tokens[start:start + n]):
                    continue
                app = resolve(name, apps)
                if app is None:
                    continue
                end = start + n
                while end < len(tokens) and _strip(tokens[end]) in _FILLER_NAME:
                    end += 1
                return opening(app, _rest(tokens, end, complete, name_done=False))
            return None

    # "Notes kholo ...", "नोट्स खोलो ...", "Notes उघडा ...": the name, then the verb
    for n in range(min(MAX_NAME_WORDS, len(tokens) - 1), 0, -1):
        name_tokens = [t for t in tokens[:n] if t not in _END_MARK]
        name = [_strip(t) for t in name_tokens if _strip(t) not in _FILLER_NAME]
        if not name:
            continue
        verb_at = n
        while verb_at < len(tokens) and tokens[verb_at] in _END_MARK:
            verb_at += 1  # Whisper's "Notes, खोलो"
        for verb, _then in _AFTER_VERBS:
            if _at(tokens, verb_at, verb):
                app = resolve(name, apps)
                if app is None:
                    break
                return opening(app, _rest(tokens, verb_at + len(verb), complete, name_done=True))
    return None
