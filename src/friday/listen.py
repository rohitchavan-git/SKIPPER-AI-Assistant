"""Hands-free mode: listen, wait for the wake word, answer out loud, repeat.

  wake word    "Friday, what's on my mind?" Anything said without it is ignored.
  follow-up    for a few seconds after she answers, talk again without the wake word
  --no-wake    every sentence is for her
  --ptt        press Enter, then speak (no wake word)
  --barge-in   talk over her to interrupt (use headphones, or she may hear herself)

Without barge-in the microphone is muted while she thinks and talks.
"""

from __future__ import annotations

import random
import re
import time

from .assistant import Assistant
from .config import Config
from .console import Console
from .speech.mic import Microphone
from .speech.stt import STT, STTError
from .speech.tts import Speaker

# Ways speech-to-text spells a wake word it half-heard.
_SOUNDALIKES = {"friday": ["friday", "fryday", "fri day", "freiday", "fridays", "friday's"]}
_LEAD_IN = r"(?:(?:hey|hi|ok|okay|yo|oi)[\s,]+)?"


def find_wake(text: str, wake_word: str) -> tuple[bool, str]:
    """(addressed, the request without the wake word)."""
    words = _SOUNDALIKES.get(wake_word.lower(), [wake_word.lower()])
    alt = "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True))
    m = re.search(rf"{_LEAD_IN}\b(?:{alt})\b[\s,.!?:;-]*", text, re.I)
    if not m:
        return False, text.strip()
    rest = (text[: m.start()] + " " + text[m.end() :]).strip(" ,.!?;:-")
    return True, " ".join(rest.split())


def run_listen(
    assistant: Assistant,
    speaker: Speaker,
    stt: STT,
    cfg: Config,
    out: Console,
    wake: bool = True,
    ptt: bool = False,
    barge_in: bool = False,
    mic: Microphone | None = None,
) -> int:
    def on_start() -> None:
        if barge_in and speaker.busy:
            speaker.stop()

    mic = mic or Microphone(on_speech_start=on_start, boost_db=(lambda: 10.0 if speaker.busy else 0.0) if barge_in else None)
    mic.start()
    if not barge_in or ptt:
        mic.mute()
    how = "Press Enter, then speak." if ptt else (
        f"Say \"{cfg.wake_word.title()}, ...\" to talk to her." if wake else "Just talk; every sentence goes to her.")
    out.info(f"Listening ({stt.name}). {how} Ctrl+C stops her talking; Ctrl+C again quits.")
    assistant.say(assistant.greeting())
    out.end()
    follow_up_until = 0.0
    try:
        while True:
            try:
                if not barge_in or ptt:
                    speaker.wait()
                    quiet = 0.3 - (time.monotonic() - speaker.last_spoke)
                    if quiet > 0:
                        time.sleep(quiet)  # let the room go quiet after her last word
                if ptt:
                    input()  # Enter to talk
                    out.info("listening...")
                    mic.unmute()
                    pcm = mic.get(timeout=12)
                    mic.mute()
                    if pcm is None:
                        out.info("(didn't hear anything)")
                        continue
                else:
                    if not barge_in and mic.muted.is_set():
                        mic.unmute()
                    pcm = mic.get(timeout=0.3)
                    if pcm is None:
                        continue
                    if not barge_in:
                        mic.mute()
                try:
                    text = stt.transcribe(pcm, mic.rate).strip()
                except STTError as e:
                    out.error(f"speech-to-text failed: {e}")
                    continue
                if not text or not re.search(r"\w", text):
                    continue
                in_follow_up = time.monotonic() < follow_up_until
                addressed, request = find_wake(text, cfg.wake_word)
                if not (addressed or in_follow_up or not wake or ptt):
                    out.info(f"(heard, not for me: {text})")
                    continue
                out.you(text)
                if not request:
                    assistant.say(random.choice([f"Yes, {cfg.title}?", "I'm listening.", f"{cfg.title}?"]))
                    out.end()
                    speaker.wait()
                    follow_up_until = time.monotonic() + cfg.follow_up_s
                    continue
                if not assistant.handle(request):
                    speaker.wait()
                    return 0
                speaker.wait()
                follow_up_until = time.monotonic() + cfg.follow_up_s
            except KeyboardInterrupt:
                if speaker.busy:
                    speaker.stop()
                    out.end()
                    out.info("(stopped)")
                    continue
                raise
    except (KeyboardInterrupt, EOFError):
        out.end()
        speaker.stop()
        return 0
    finally:
        mic.stop()
