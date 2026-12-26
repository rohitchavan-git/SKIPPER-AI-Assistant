"""Sarvam AI, for Hindi, Marathi and the other Indian languages (`--stt sarvam`, `--tts sarvam`, #19).

Nothing to install: it works over the network with your own key (`skipper key set sarvam`). It is never
used unless you choose it, because your recordings (or his sentences, for the voice) then go to Sarvam.

This file has the ears and what the ears and the voice share; the voice is SarvamVoice in tts.py.
API: https://docs.sarvam.ai
"""

from __future__ import annotations

import json
import re

from ..languages import HINGLISH, is_hinglish, is_roman_marathi, marathi_or_hindi
from .audio import pcm_to_wav
from .stt import _APPS, STTError

API = "https://api.sarvam.ai"
EARS_MODEL = "saaras:v4"
VOICE_MODEL = "bulbul:v3"  # one set of speakers for all of its languages, Marathi included
MAX_SECONDS = 29  # Sarvam takes 30 seconds in one request
ENGLISH_AND_INDIAN = {"en", "hi", "mr", "gu", "bn", "pa", "ta", "te", "kn", "ml", "od", "ur", "ne", "as", "kok", "ks",
                      "sd", "sa", "sat", "mni", "brx", "mai", "doi"}  # what its ears know
SPOKEN = {"en", "hi", "mr", "gu", "bn", "pa", "ta", "te", "kn", "ml", "od"}  # what its voice speaks
NO_KEY = "Sarvam needs your key: run `skipper key set sarvam` in Terminal (get one at dashboard.sarvam.ai)"
# How sure it is of the words isn't in its answer, so a "yes" heard this way is never sure enough to count
# as your answer to his questions (YES_MIN_CONFIDENCE in ears.py): the Yes button does. "No" and "stop" count.
UNSURE = -1.0


def problem(r) -> str:
    """What went wrong, from its HTTP answer, in words you can act on."""
    if r.status_code in {401, 403}:
        return "Sarvam didn't accept your key: set it again with `skipper key set sarvam`"
    try:
        code = str(r.json()["error"]["code"])
    except Exception:  # no JSON, or another shape
        code = ""
    if r.status_code == 402 or code == "insufficient_quota_error":
        return "your Sarvam credit is used up: add some at dashboard.sarvam.ai"
    if r.status_code == 429:
        return "too many requests to Sarvam just now: try again in a moment"
    return f"Sarvam: HTTP {r.status_code}"


def iso(code: str) -> str:
    """hi-IN -> hi, od-IN -> or, the code the rest of SKIPPER uses."""
    code = (code or "").split("-")[0].lower()
    return {"od": "or", "unknown": ""}.get(code, code)


def ears_language(code: str) -> str:
    """Your language as Sarvam names it: hi -> hi-IN, "" -> unknown (it finds out)."""
    code = (code or "").split("-")[0].lower()
    if not code:
        return "unknown"
    code = {HINGLISH: "hi", "or": "od"}.get(code, code)
    if code not in ENGLISH_AND_INDIAN:
        raise STTError(f"Sarvam understands Indian languages and English, not {code!r}: "
                       "choose On this Mac for your voice, or another language")
    return f"{code}-IN"


class SarvamSTT:
    """Hindi and Marathi come back in Devanagari with the English words in English letters ("Safari खोलो");
    Hinglish comes back in Roman letters."""

    live_ok = False  # every reading is paid for and leaves the Mac: only what you finished saying is sent

    never_sure = True  # see UNSURE: a spoken yes is always sent to the button

    def __init__(self, model: str = "", api_key: str | None = None, language: str = "", who: str = "Rohit") -> None:
        if not api_key:
            raise STTError(NO_KEY)
        import httpx

        self.model = model if ":" in model else f"saaras:{model}" if model else EARS_MODEL
        self.name = f"sarvam:{self.model}"
        self.key = api_key
        self.language = ears_language(language)
        self.mode = "translit" if language.lower() == HINGLISH else "codemix"
        self.who = who  # the wake word; Settings changes it while he runs
        self.last_language = ""
        self.last_confidence = UNSURE
        self.http = httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))

    def transcribe(self, pcm: bytes, rate: int) -> str:
        self.last_language = ""
        most = MAX_SECONDS * rate * 2  # 16-bit samples
        texts = [self._read(pcm[at:at + most], rate) for at in range(0, len(pcm), most)]
        return " ".join(t for t in texts if t)

    def _read(self, pcm: bytes, rate: int) -> str:
        data = {"model": self.model, "mode": self.mode, "language_code": self.language}
        if self.model == EARS_MODEL:  # names it should spell right; older models don't take them
            data["keyterms"] = json.dumps([self.who, *_APPS.split(", ")], ensure_ascii=False)
        try:
            r = self.http.post(f"{API}/speech-to-text", data=data, headers={"api-subscription-key": self.key},
                               files={"file": ("speech.wav", pcm_to_wav(pcm, rate), "audio/wav")})
        except Exception as e:
            raise STTError(f"couldn't reach Sarvam ({type(e).__name__}): check your connection, or choose "
                           "On this Mac for your voice in Settings") from e
        if r.status_code != 200:
            raise STTError(problem(r))
        try:
            answer = r.json()
            text = str(answer.get("transcript") or "").strip()
        except (ValueError, AttributeError) as e:
            raise STTError("Sarvam sent an answer I couldn't read") from e
        if text:
            self.last_language = iso(answer.get("language_code") or self.language)
        return text


# ---- the voice: which language a sentence is in ------------------------------------------

_SCRIPTS = (("bn", "\u0980-\u09ff"), ("pa", "\u0a00-\u0a7f"), ("gu", "\u0a80-\u0aff"), ("od", "\u0b00-\u0b7f"),
            ("ta", "\u0b80-\u0bff"), ("te", "\u0c00-\u0c7f"), ("kn", "\u0c80-\u0cff"), ("ml", "\u0d00-\u0d7f"))
_OTHER_SCRIPTS = re.compile("[\u0370-\u05ff\u0600-\u06ff\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def voice_language(text: str, reply_language: str = "") -> str:
    """The language to speak a sentence in (mr-IN), by its script and words, then by your Reply language.
    "" when Sarvam's voice doesn't speak it."""
    reply = (reply_language or "").split("-")[0].lower()
    for code, letters in _SCRIPTS:
        if re.search(f"[{letters}]", text):
            return f"{code}-IN"
    if re.search("[\u0900-\u097f]", text):
        code = marathi_or_hindi(text) or (reply if reply in {"mr", "ne"} else "hi")
        return f"{code}-IN" if code in SPOKEN else ""
    if _OTHER_SCRIPTS.search(text):
        return ""
    if is_roman_marathi(text):
        return "mr-IN"
    if is_hinglish(text):
        return "hi-IN"
    # Roman letters: English, unless he answers you in a language written in them that it doesn't speak
    return "" if reply in {"es", "fr", "de", "it", "pt", "nl", "tr", "id", "vi"} else "en-IN"
