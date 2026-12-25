"""Waiting through your pauses, instead of answering half a sentence (#14).

The voice detector ends an utterance after 0.7 s of quiet (speech/vad.py), but people pause longer than that
in the middle of a thought. So the microphone stays on while your words are read, and he goes on listening when

  - you're already talking again, or
  - what you said can't be the end: "open Notes and", "Rahul ko", "नोट्स खोलो और", or a trailing comma.

A sentence that sounds finished is answered at once, as before. One that doesn't gets HOLD_S more seconds; if you
say nothing in that time, he takes it as it is.
"""

from __future__ import annotations

import re
import time
from typing import Callable

HOLD_S = 2.0  # how long he waits for the rest of an unfinished sentence
MAX_PIECES = 6  # a television in the room can't keep him listening for ever

# Words a request doesn't end on. Left out on purpose, because requests do end on them: on, in, off, that, so,
# also, me ("turn it on", "log in", "do that", "call me"), and matlab (an app too).
_HANGING = set("""and or but because to the a an with from of my your if then when um umm uh uhh erm hmm
aur ya lekin magar phir fir kyunki agar ki ka ke ko se mein tatha aani ani kinva mag karan""".split()) | set("""
और या लेकिन मगर फिर क्योंकि अगर कि की का के को से में पर तो आणि किंवा पण मग कारण जर""".split())
_LAST_WORD = re.compile(r"([^\W\d_][\w\u0900-\u0963']*)[\s.\u2026\u0964]*$")
_TRAILS_OFF = re.compile(r"(?:[,;:\u2026\u2013\u2014-]|\.\.\.)\s*$")
_ENDS = " \t.,;:\u2026\u2013\u2014-\u0964"


def patient(cfg) -> bool:
    """Settings > Your pauses."""
    return (getattr(cfg, "pauses", "wait") or "wait").lower() == "wait"


def unfinished(text: str) -> bool:
    """Whether `text` stops in the middle of a thought. Whisper likes to put a full stop after anything, so
    "Open Notes and." counts too; a question mark is believed."""
    text = text.strip()
    if not text or text.endswith(("?", "!")):
        return False
    if _TRAILS_OFF.search(text):
        return True
    last = _LAST_WORD.search(text)
    return last is not None and last.group(1).lower() in _HANGING


def join(first: str, second: str) -> str:
    """Two pieces of one request: "Open Notes and." + "write milk" -> "Open Notes and write milk"."""
    first, second = first.strip(), second.strip()
    if not first or not second:
        return first or second
    return f"{first.rstrip(_ENDS) if unfinished(first) else first} {second}"


def hear_out(
    mic,
    read: Callable[[bytes], tuple[str, str]],
    pcm: bytes,
    request: Callable[[str], str | None] = lambda text: text,
    stopped: Callable[[], bool] = lambda: False,
    on_piece: Callable[[str], None] | None = None,
    hold_s: float = HOLD_S,
) -> tuple[str, str]:
    """Read `pcm`, and whatever you go on to say: (text, language). The microphone must still be on.

    `request` gives the request in what was heard, or None when it isn't for him (then he doesn't wait).
    `on_piece` is told what he has so far, each time he goes on listening. An error reading a later piece is
    raised, never swallowed: half a request could mean the opposite of the whole."""
    text, language = read(pcm)
    for _ in range(MAX_PIECES - 1):
        mine = request(text) if text else ""
        if stopped() or mine is None or not (_talking(mic) or mine and unfinished(text)):
            break
        if on_piece is not None:
            on_piece(text)
        more = _next_piece(mic, stopped, hold_s)
        if not more:
            break
        rest, heard = read(more)
        if not rest and not _talking(mic):  # a cough, a door
            break
        text, language = join(text, rest), language or heard
    return text, language


def _talking(mic) -> bool:
    return bool(getattr(mic, "talking", False))


def _next_piece(mic, stopped: Callable[[], bool], hold_s: float) -> bytes | None:
    until = time.monotonic() + hold_s
    while not stopped():
        pcm = mic.get(timeout=0.1)
        if pcm is not None:
            return pcm
        if time.monotonic() >= until and not _talking(mic):
            return None
    return None
