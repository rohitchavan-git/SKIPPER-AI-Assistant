"""The apps installed on this Mac, so "open chrome", "vs code" or "व्हॉट्सॲप उघड" finds the real one.

The list is read from the Applications folders on this Mac and stays here: it is never sent to the brain.
"""

from __future__ import annotations

import difflib
import re
import time
from pathlib import Path

ROOTS = [Path("/Applications"), Path("/Applications/Utilities"), Path("/System/Applications"),
         Path("/System/Applications/Utilities"), Path.home() / "Applications"]
REFRESH_S = 300.0

# What people call apps, in English, Hindi and Marathi, and the name the Mac uses.
ALIASES = {
    "chrome": "Google Chrome", "google": "Google Chrome", "vs code": "Visual Studio Code", "vscode": "Visual Studio Code",
    "code": "Visual Studio Code", "word": "Microsoft Word", "excel": "Microsoft Excel",
    "powerpoint": "Microsoft PowerPoint", "ppt": "Microsoft PowerPoint", "outlook": "Microsoft Outlook",
    "teams": "Microsoft Teams", "onenote": "Microsoft OneNote", "settings": "System Settings",
    "system preferences": "System Settings", "preferences": "System Settings", "app store": "App Store",
    "photos": "Photos", "camera": "Photo Booth", "files": "Finder", "browser": "Safari", "terminal": "Terminal",
    "calculator": "Calculator", "calendar": "Calendar", "music": "Music", "maps": "Maps", "mail": "Mail",
    "notes": "Notes", "reminders": "Reminders", "messages": "Messages", "facetime": "FaceTime",
    # Hindi and Marathi
    "नोट्स": "Notes", "नोट": "Notes", "सफारी": "Safari", "क्रोम": "Google Chrome", "मेल": "Mail",
    "कैलकुलेटर": "Calculator", "कॅल्क्युलेटर": "Calculator", "कॅलक्युलेटर": "Calculator", "कॅलेंडर": "Calendar",
    "कैलेंडर": "Calendar", "व्हाट्सएप": "WhatsApp", "व्हॉट्सऐप": "WhatsApp", "व्हॉट्सॲप": "WhatsApp",
    "व्हाट्सअप": "WhatsApp", "व्हॉट्सअप": "WhatsApp", "फाइंडर": "Finder", "फाईंडर": "Finder",
    "सेटिंग्स": "System Settings", "सेटिंग्ज": "System Settings", "सेटिंग": "System Settings",
    "टेक्स्टएडिट": "TextEdit", "टेक्स्ट एडिट": "TextEdit", "म्यूज़िक": "Music", "म्युझिक": "Music",
    "फ़ोटो": "Photos", "फोटो": "Photos", "मैप्स": "Maps", "मॅप्स": "Maps", "रिमाइंडर": "Reminders",
    "टर्मिनल": "Terminal", "यूट्यूब": "YouTube", "स्पॉटिफ़ाई": "Spotify", "स्पॉटिफाय": "Spotify",
    "टेलीग्राम": "Telegram", "टेलिग्राम": "Telegram", "ज़ूम": "zoom.us", "झूम": "zoom.us", "zoom": "zoom.us",
}

_cache: tuple[float, list[str]] | None = None


def installed(roots: list[Path] | None = None) -> list[str]:
    """Names of the apps in the Applications folders (one level of subfolders too, such as Setapp's)."""
    global _cache
    if roots is None and _cache and time.monotonic() - _cache[0] < REFRESH_S:
        return _cache[1]
    names: set[str] = set()
    for root in roots if roots is not None else ROOTS:
        try:
            for p in root.iterdir():
                if p.suffix == ".app":
                    names.add(p.stem)
                elif p.is_dir() and not p.name.startswith("."):
                    names.update(q.stem for q in p.glob("*.app"))
        except OSError:
            continue
    found = sorted(names, key=str.lower)
    if roots is None:
        _cache = (time.monotonic(), found)
    return found


def _key(name: str) -> str:
    return re.sub(r"[\s._\-'’]+", "", (name or "").lower())


def resolve(name: str, apps: list[str] | None = None) -> str | None:
    """The installed app this name means ("chrome" → "Google Chrome", "व्हॉट्सॲप" → "WhatsApp"), or None.
    Exact names win; then what people call it; then one app whose name starts with or contains it; then a
    close spelling."""
    apps = installed() if apps is None else apps
    want = " ".join((name or "").split()).strip()
    if not want or not apps:
        return None
    by_key = {_key(a): a for a in apps}
    k = _key(want)
    if k in by_key:
        return by_key[k]
    alias = ALIASES.get(want.lower()) or ALIASES.get(want)
    if alias and _key(alias) in by_key:
        return by_key[_key(alias)]
    if len(k) >= 3:
        starts = [a for a in apps if _key(a).startswith(k)]
        if len(starts) == 1:
            return starts[0]
        inside = [a for a in apps if k in _key(a)]
        if len(inside) == 1:
            return inside[0]
    close = difflib.get_close_matches(k, list(by_key), n=1, cutoff=0.82)
    return by_key[close[0]] if close else None


def suggest(name: str, apps: list[str] | None = None, n: int = 2) -> list[str]:
    """Installed apps whose names look like this one, for "did you mean ...?"."""
    apps = installed() if apps is None else apps
    by_key = {_key(a): a for a in apps}
    return [by_key[k] for k in difflib.get_close_matches(_key(name), list(by_key), n=n, cutoff=0.5)]
