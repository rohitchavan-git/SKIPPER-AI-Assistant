"""Playing something on YouTube, without the screen: "play Tum Hi Ho on YouTube", "open Safari and YouTube, play a
song from Aashiqui 2", "youtube par lofi chalao", "YouTube वर गाणी लाव".

wants() reads the request; first_video() asks YouTube's own search page, as your browser would, for the first
video, so its page can be opened and starts by itself. Opening only the search page (the `youtube` command) plays
nothing, and at the control level Guide he can't click a result for you.
"""

from __future__ import annotations

import json
import re
from typing import Callable

BROWSERS = {"safari": "Safari", "chrome": "Google Chrome", "google chrome": "Google Chrome", "firefox": "Firefox",
            "arc": "Arc", "brave": "Brave Browser", "edge": "Microsoft Edge", "सफारी": "Safari", "सफ़ारी": "Safari",
            "क्रोम": "Google Chrome", "गूगल क्रोम": "Google Chrome"}
SEARCH = "https://www.youtube.com/results"
WAIT_S = 6.0
MAX_PAGE = 4_000_000  # bytes of the search page he reads

_YT = r"(?:youtube(?:\.com)?|you tube|यूट्यूब|यूट्युब|युट्यूब)"
_B = "(?:" + "|".join(sorted(map(re.escape, BROWSERS), key=len, reverse=True)) + ")"
_AND = r"(?:and|then|aur|phir|ani|और|फिर|आणि|मग)"
_OPEN_AFTER = (r"(?:kholo|kholiye|khol do|khol ke|kholkar|khol kar|open karo|खोलो|खोल दो|खोलिए|खोलकर|खोल कर|खोल के|"
               r"उघड|उघडा|उघडून)")
_ON = r"(?:par|pe|per|mein|me|पर|पे|में|वर|मध्ये)"
# What may come before "play" in English: only opening the browser or YouTube
_LEAD = re.compile(rf"^(?:(?:open|launch|start|go|visit|search|find|to|up|the|my|a|new|tab|app|website|browser|on|in|{_AND}|{_B}|{_YT})\s+)*$")
_TAIL = re.compile(rf"\s+(?:on|in|from|using|with)\s+(?:the\s+|my\s+)?(?P<w>{_YT}|{_B}|(?:the )?browser)$")
# "Safari kholo aur", "YouTube par": what may come before the song in Hindi, Hinglish and Marathi
_FRONT = re.compile(rf"^(?:{_AND}\s+|(?:{_B}|{_YT})(?:\s*{_ON}|\s+{_OPEN_AFTER})\s+|(?:mera|meri|zara|मेरा|ज़रा|जरा)\s+)")
_VERB = re.compile(r"\s+(?:play karo|play kar do|play kar|bajao|baja do|bajaiye|chalao|chala do|chalaiye|lagao|laga do|"
                   r"lagaiye|sunao|suna do|lav|lava|vajav|प्ले करो|प्ले कर दो|प्ले कर|बजाओ|बजा दो|बजाइए|चलाओ|चला दो|चलाइए|"
                   r"लगाओ|लगा दो|लगाइए|सुनाओ|सुना दो|लाव|लावा|वाजव|वाजवा|चालव|चालवा)$")
# "play a song from Aashiqui 2": a song by name with no player named is looked for on YouTube
_SONG = re.compile(r"^play (?:me |a |an |the |some |any |one )*(?P<w>(?:[\w-]+ )?(?:songs?|gaana|gaane|gana|gane|music video|"
                   r"trailer) (?:from|of|by|called|named) \S.*)$")
_PLAYER = re.compile(r"\b(?:spotify|music app|apple music|itunes|library|playlists?|downloads?|folder|files?|vlc|jiosaavn|"
                     r"saavn|gaana app|wynk|hotstar|netflix|prime|my|on|in)\b")
# More work after the song, or nothing named: the brain's to work out
_MORE = re.compile(r"\b(?:and|then)\s+(?:then\s+)?(?:open|send|set|turn|make|write|search|close|tell|remind|add|share|"
                   r"download|pause|stop|go|put|lower|raise|mute|message|call)\b|\b(?:aur|phir) .*\b(?:karo|do|bhejo)$")
_VAGUE = re.compile(r"^(?:it|this|that|these|those|one|(?:the |this |that )?(?:next|previous|last|first|second)?\s*"
                    r"(?:one|video|song|result)|again|ye|yeh|isko|ise|यह|ये|इसे|हे)$")


def wants(text: str) -> tuple[str, str] | None:
    """(what to play, the browser you named or "") when the whole request is to play something on YouTube. `text`
    is lower case, without his name (instant._normalize)."""
    t = " ".join(re.sub(r"[,;:।]+|\.(?=\s|$)", " ", text).split())
    named = re.search(rf"(?<!\S){_B}(?!\S)", t)
    browser = BROWSERS[named.group()] if named else ""
    t = re.sub(r"\bplaysongs?\b", "play song", t)
    t = re.sub(rf"\s+(?:{_AND}\s+)?(?:search|find|look)(?: for)? (?:that|it|this)(?: (?:on|in) (?:{_YT}|{_B}))*$",
               lambda m: " on youtube" if re.search(_YT, m.group()) else "", t)
    # "play song on safari youtube from aashiqui 2": where to play it, said in the middle, goes to the end
    if m := re.match(rf"^(play .*?)\s+(?:on|in)\s+((?:(?:{_B}|{_YT}|on|in|and)\s+)+)(?!(?:{_B}|{_YT}|on|in)(?:\s|$))(\S.*)$", t):
        if re.search(_YT, m.group(2)) and not re.search(_YT, m.group(3)):
            t = f"{m.group(1)} {m.group(3)} on youtube"
        elif re.search(_YT, m.group(2)):
            t = f"{m.group(1)} {m.group(3)}"
    if not re.search(_YT, t):
        song = _SONG.match(t)
        if song and not named and not _PLAYER.search(t) and not _MORE.search(t) and len(t) <= 150:
            return song.group("w"), ""
        return None
    before, play, what = t.partition("play ") if t.startswith("play ") else t.partition(" play ")
    if play and _LEAD.match(f"{before.strip()} ".lstrip()):
        if not re.search(_YT, before):  # "play X on youtube": only at the end, or it's part of what you want
            if not re.search(rf"\s(?:on|in|from)\s+(?:the\s+)?{_YT}(?:\s+(?:on|in|using|with)\s+(?:the\s+|my\s+)?"
                             rf"(?:{_B}|browser))?$", what):
                return None
        while m := _TAIL.search(what):
            what = what[:m.start()]
        what = re.sub(r"^(?:me|us|the|a|some|for me)\s+(?=\S)", "", what)
    elif m := _VERB.search(t):
        what = t[:m.start()]
        while m := _FRONT.match(what + " "):
            what = (what + " ")[m.end():].strip()
        if re.search(rf"(?:{_B}|{_YT})\s*{_ON}$", what):  # "tum hi ho youtube par chalao"
            what = re.sub(rf"\s*(?:{_B}|{_YT})\s*{_ON}$", "", what)
        if re.search(_YT, what) or re.search(_OPEN_AFTER, what):
            return None
    else:
        return None
    what = what.strip(" .!?")
    if not what or len(what) > 150 or _VAGUE.match(what) or _MORE.search(what):
        return None
    return what, browser


def _fetch(query: str) -> str:
    import httpx

    with httpx.stream("GET", SEARCH, params={"search_query": query}, timeout=WAIT_S, follow_redirects=True,
                      headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                                             "(KHTML, like Gecko) Version/18.0 Safari/605.1.15",
                               "Accept-Language": "en-IN,en;q=0.9"}) as r:
        r.raise_for_status()
        got = b""
        for piece in r.iter_bytes():
            got += piece
            if len(got) > MAX_PAGE:
                break
        return got.decode("utf-8", "replace")


_VIDEO = re.compile(r'"videoRenderer":\{"videoId":"([\w-]{11})"')
_TITLE = re.compile(r'"title":\{"runs":\[\{"text":("(?:[^"\\]|\\.)*")')


def first_video(query: str, fetch: Callable[[str], str] | None = None) -> tuple[str, str] | None:
    """(video id, title) of the first video YouTube finds (ads aren't videoRenderers); None when it can't be read:
    no network, or a page that looks different now."""
    try:
        page = (fetch or _fetch)(query)
    except Exception:  # offline, slow, refused: the search page opens instead
        return None
    m = _VIDEO.search(page)
    if m is None:
        return None
    t = _TITLE.search(page, m.end(), m.end() + 6000)
    try:
        title = " ".join(json.loads(t.group(1)).split()) if t else ""
    except ValueError:
        title = ""
    return m.group(1), title[:80]
