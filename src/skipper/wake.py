"""The wake word: is a sentence for him ("Rohit, ...", "Arre Rohit ...", "रोहित ...")? "Rohit" by
default, since SKIPPER is Rohit's; Settings > Wake word (SKIPPER_WAKE_WORD) picks any other.

A word you choose is heard however speech-to-text spells it: "Jarvis", "Jarvis's", or "जार्विस" inside a
Hindi or Marathi sentence. Both are turned into a rough sound key and compared, near the start or end of
what you said, where you'd call him."""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

DEFAULT_WAKE_WORD = "rohit"

# Ways speech-to-text spells a wake word it half-heard, in Latin letters and in Devanagari
# (how Whisper writes the name inside a Hindi or Marathi sentence).
_SOUNDALIKES = {
    "rohit": ["rohit", "rohith", "rohit's", "rohits", "rohet", "rohitt", "ro hit", "row hit", "roe hit", "rowhit",
              "रोहित", "रोहीत", "रोहिट", "रोहित्", "रोहितजी", "रोहित जी"],
    "skipper": ["skipper", "skiper", "skipper's", "skippers", "skip him", "skippar", "skip per",
                "स्किपर", "स्कीपर", "स्किप्पर", "स्कीप्पर"],
}
_LEAD_IN = r"(?:(?:hey|hi|ok|okay|yo|oi|arre|arey|oye|suno|हे|अरे|सुनो|हाय|हाई)[\s,.!।]+)?"
# "Hi Rohit" as Whisper may write it: other words elsewhere ("kaisa hai Rohit"), so only at the very start
_HI_AT_START = r"(?:^\s*(?:high|hai|hy|hay|है)[\s,.!।]+)?"
# Word edges that also work for scripts whose vowel signs aren't "word" characters to `\b`.
_EDGE_BEFORE = r"(?<![\w\u0900-\u097f])"
_EDGE_AFTER = r"(?![\w\u0900-\u097f])"
_TOKEN = re.compile(r"[\w\u0900-\u097f']+")


def find_wake(text: str, wake_word: str) -> tuple[bool, str]:
    """(addressed, the request without the wake word)."""
    word = unicodedata.normalize("NFC", wake_word.strip().lower())
    words = list(_SOUNDALIKES.get(word) or _SOUNDALIKES.get(romanize(word)) or [word])
    words += [t for t in _near_the_edges(text) if t.lower() not in words and sounds_like(t, word)]
    alt = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True))
    if len(word) >= 5:  # written as one word: "Hirohit", "Hirohito", "हायरोहित"
        joined = "|".join(re.escape(w) for w in words if " " not in w)
        text = re.sub(rf"^\s*(?:hi|हाय|हाई)(?=(?:{joined})o?{_EDGE_AFTER})((?:{joined}))o?", r"hi \1", text, flags=re.I)
    m = re.search(rf"{_HI_AT_START}{_LEAD_IN}{_EDGE_BEFORE}(?:{alt}){_EDGE_AFTER}[\s,.!?:;।-]*", text, re.I)
    if not m:
        return False, text.strip()
    rest = (text[: m.start()] + " " + text[m.end() :]).strip(" ,.!?;:-")
    return True, " ".join(rest.split())


def _near_the_edges(text: str) -> list[str]:
    """Where you'd call him: the first three words ("hey", "arre" and the name) and the last two."""
    tokens = _TOKEN.findall(unicodedata.normalize("NFC", text))
    return tokens[:3] + tokens[3:][-2:]


# ---- sound keys -----------------------------------------------------------------------------

_DEV_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलळवशषसह",
                           "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l l v sh sh s h".split()))
_DEV_NUKTA = {"k": "q", "kh": "kh", "g": "g", "j": "z", "d": "r", "dh": "rh", "ph": "f", "y": "y"}
_DEV_VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri", "ए": "e", "ऐ": "ai",
               "ओ": "o", "औ": "au", "ऑ": "o", "ॲ": "a", "ऍ": "e"}
_DEV_SIGNS = {"ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "े": "e", "ै": "ai", "ो": "o",
              "ौ": "au", "ॉ": "o", "ॅ": "e"}


def romanize(text: str) -> str:
    """Devanagari in plain Latin letters, the way it sounds ("रोहित" -> "rohit", "जार्विस" -> "jaarvis").
    A consonant's built-in "a" is dropped at the end of a word, as Hindi and Marathi speakers do."""
    out: list[str] = []
    pending = False  # the last consonant still has its built-in "a"
    for ch in unicodedata.normalize("NFC", text):
        if ch in _DEV_CONSONANTS:
            if pending:
                out.append("a")
            out.append(_DEV_CONSONANTS[ch])
            pending = True
        elif ch == "\u093c" and out:  # nukta: ज़ is "z", फ़ is "f"
            out[-1] = _DEV_NUKTA.get(out[-1], out[-1])
        elif ch in _DEV_SIGNS:
            out.append(_DEV_SIGNS[ch])
            pending = False
        elif ch == "\u094d":  # virama: no "a"
            pending = False
        elif ch in _DEV_VOWELS or ch in "ंँः":
            if pending:
                out.append("a")
            out.append(_DEV_VOWELS.get(ch) or ("h" if ch == "ः" else "n"))
            pending = False
        else:  # a space or a Latin letter ends the word: its last "a" is silent
            pending = False
            out.append(ch)
    return "".join(out)


def sound_key(word: str) -> str:
    """A rough key for how a word sounds, the same for spellings that sound alike: "Rohith", "rohit" and
    "रोहित" -> "rohit"; "Skipper" and "स्किपर" -> "skiper" and "skipar"."""
    w = re.sub(r"'s$", "", romanize(word.lower()))
    w = re.sub(r"[^a-z]", "", w)
    w = w.replace("ph", "f").replace("ck", "k").replace("q", "k").replace("x", "ks").replace("w", "v")
    w = w.replace("z", "j").replace("ch", "\x01").replace("c", "k").replace("\x01", "c").replace("sh", "s")
    w = re.sub(r"([kgcjtdpbr])h", r"\1", w)  # kh, gh, th, dh, bh: Whisper writes either
    for long, short in (("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("aa", "a"), ("ai", "e"), ("ay", "e"),
                        ("ei", "e"), ("ey", "e"), ("au", "o"), ("aw", "o")):
        w = w.replace(long, short)
    w = re.sub(r"y$", "i", w)
    w = re.sub(r"n(?=[pbm])", "m", w)  # कंप्यूटर: the "n" before "p" is an "m"
    return re.sub(r"(.)\1+", r"\1", w)


def sounds_like(heard: str, wake_word: str) -> bool:
    """Does a word Whisper wrote sound like the wake word? The same key, or for words of five letters and
    more, the same consonants in the same order and most of the rest ("frede" for "fride")."""
    a, b = sound_key(heard), sound_key(wake_word)
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < 5:  # "tera" (your) must not wake "Tara"
        return False
    bones = re.sub(r"[aeiouy]", "", a)
    return (len(bones) >= 2 and bones == re.sub(r"[aeiouy]", "", b)
            and SequenceMatcher(None, a, b).ratio() >= 0.7)


# ---- a wake word you type -------------------------------------------------------------------

_LEAD_WORDS = r"(?:hey|hi|ok|okay|yo|arre|arey|oye|suno|हे|अरे|सुनो|हाय|हाई)"
# Words said all the time: as a wake word, he'd wake on half of what you say.
_TOO_COMMON = {
    "the", "a", "an", "and", "or", "is", "it", "to", "you", "i", "me", "my", "we", "he", "he", "they", "this",
    "that", "hello", "please", "thanks", "open", "close", "play", "what", "how", "why", "when", "where", "who",
    "hmm", "so", "now", "go", "do", "hai", "aur", "kya", "ka", "ki", "ke", "mera", "meri", "tum", "aap", "bhai",
    "यह", "है", "और", "का", "की", "के", "क्या", "मेरा", "आप", "तुम", "मी", "आहे", "काय", "भाई",
}


def clean_wake_word(text: str) -> tuple[str, str]:
    """The wake word you typed, tidied ("  Jarvis! " -> "jarvis", "Hey Jarvis" -> "jarvis", since "hey" in
    front always works), and what's wrong with it, or "" if nothing. ("", "") means the default."""
    from .languages import is_stop, yes_or_no

    w = unicodedata.normalize("NFC", text).strip().strip(" ,.!?;:\"'“”‘’…।").lower()
    w = re.sub(r"[\s\-_]+", " ", w.replace(".", " "))  # "Mr. Stark" -> "mr stark"
    w = re.sub(rf"^{_LEAD_WORDS}[\s,]+(?=\S)", "", w)
    if not w:
        return "", ""
    if not all(ch.isalpha() or ch in " '" or unicodedata.category(ch).startswith("M") for ch in w):
        return w, "Use letters only, like a name: no numbers or symbols."
    if len(w.split()) > 2:
        return w, "One or two words work best, like a name."
    if len(w.replace(" ", "")) < 3:
        return w, "That's too short: other words that sound like it would wake SKIPPER."
    if w in _TOO_COMMON or re.fullmatch(_LEAD_WORDS, w):
        return w, f"\u201c{w}\u201d comes up in almost everything you say. A name works best."
    if yes_or_no(w) is not None or is_stop(w):
        return w, f"\u201c{w}\u201d already means yes, no or stop to SKIPPER. Pick a name."
    return w, ""
