"""The wake word: is a sentence for her ("Friday, ...", "Arre Friday ...", "फ्राइडे ...")?"""

from __future__ import annotations

import re

# Ways speech-to-text spells a wake word it half-heard, in Latin letters and in Devanagari
# (how Whisper writes "Friday" inside a Hindi or Marathi sentence).
_SOUNDALIKES = {"friday": ["friday", "fryday", "fri day", "freiday", "fridays", "friday's",
                           "फ्राइडे", "फ्रायडे", "फ़्राइडे", "फ्राईडे", "फ्राइडेय"]}
_LEAD_IN = r"(?:(?:hey|hi|ok|okay|yo|oi|arre|arey|oye|suno|हे|अरे|सुनो)[\s,]+)?"
# Word edges that also work for scripts whose vowel signs aren't "word" characters to `\b`.
_EDGE_BEFORE = r"(?<![\w\u0900-\u097f])"
_EDGE_AFTER = r"(?![\w\u0900-\u097f])"


def find_wake(text: str, wake_word: str) -> tuple[bool, str]:
    """(addressed, the request without the wake word)."""
    words = _SOUNDALIKES.get(wake_word.lower(), [wake_word.lower()])
    alt = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True))
    m = re.search(rf"{_LEAD_IN}{_EDGE_BEFORE}(?:{alt}){_EDGE_AFTER}[\s,.!?:;।-]*", text, re.I)
    if not m:
        return False, text.strip()
    rest = (text[: m.start()] + " " + text[m.end() :]).strip(" ,.!?;:-")
    return True, " ".join(rest.split())
