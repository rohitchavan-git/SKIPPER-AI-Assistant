"""Listening while he works: your spoken yes or no to his questions, and "stop" or "Rohit, ..." to
stop him or give him a new task.

    "stop", "bas", "cancel", "Rohit!"                -> on_stop()
    "wait", "hold on", "ruko", "थांबा"                -> on_pause() (he lets go until you say carry on)
    "carry on", "aage karo", "पुढे कर"                 -> on_carry_on()
    while his badges are up: "two", "the red one"    -> on_choice(words) (which one you mean)
    "Rohit, open Safari instead"                     -> on_redirect("open Safari instead", language)
    while he asks: "haan", "हो", "no", "nako"         -> on_answer(True / False)
    anything else (people talking, the TV)            -> ignored

Speech becomes text on this Mac (Whisper), or wherever `--stt` sends it (sarvam, openai, groq). Only a new task goes to the model, as any request does.
"""

from __future__ import annotations

import threading
from typing import Callable

from ..languages import heard_style, is_carry_on, is_pause, is_stop, yes_or_no
from ..wake import find_wake

YES_MIN_CONFIDENCE = -0.5  # a spoken yes must be heard clearly (a no or a stop may be unsure: they're safe)


def ears_languages(language: str = "") -> tuple[str, ...]:
    """The languages his ears expect: English, Hindi and Marathi, and the one set in Settings."""
    code = (language or "").split("-")[0].lower()
    code = "hi" if code == "hinglish" else code
    base = ["en", "hi", "mr"]
    if code and code not in base:
        base.append(code)
    return tuple(base)


class Ears:
    def __init__(
        self,
        mic,
        stt,
        wake_word: str,
        on_stop: Callable[[], None],
        on_redirect: Callable[[str, str], None],
        on_answer: Callable[[bool], None] | None = None,
        quiet: Callable[[], bool] = lambda: False,
        log: Callable[[str], None] | None = None,
        on_refused_yes: Callable[[], None] | None = None,
        on_unsure_yes: Callable[[], None] | None = None,
        languages: tuple[str, ...] = (),
        on_pause: Callable[[], bool] | None = None,
        on_carry_on: Callable[[], bool] | None = None,
        on_choice: Callable[[str], bool] | None = None,
    ) -> None:
        self.mic, self.stt, self.wake_word = mic, stt, wake_word
        self.on_stop, self.on_redirect, self.on_answer = on_stop, on_redirect, on_answer
        self.quiet = quiet  # True while his own voice is playing: don't listen to himself
        self.log = log
        self.on_refused_yes = on_refused_yes
        self.on_unsure_yes = on_unsure_yes  # a yes to these ears never counts: tell you to use the button
        self.on_pause, self.on_carry_on = on_pause, on_carry_on  # "wait" and "carry on" (review N1)
        self.on_choice = on_choice  # "the red one", "two", while his numbered badges are up (Q17)
        self.languages = languages  # what you speak: short words are only heard as one of these
        self._expecting = False
        self._accept_yes = True
        self._running = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- the owner's side --------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._running.is_set()

    def start(self) -> None:
        if self._running.is_set():
            return
        self.mic.unmute()
        self._running.set()
        self._thread = threading.Thread(target=self._loop, name="skipper-ears", daemon=True)
        self._thread.start()

    def close(self) -> None:
        """Stop listening (the microphone itself is the owner's to stop or mute)."""
        self._running.clear()
        self.expect(False)
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=5)
        self._thread = None
        self.mic.mute()

    def expect(self, on: bool, accept_yes: bool = True) -> None:
        """He is asking (on) or done asking. With accept_yes False (spending money), a spoken yes
        doesn't count: only the Yes button or a typed y does. A spoken no always counts."""
        self._accept_yes = accept_yes
        self._expecting = on

    # ---- hearing -------------------------------------------------------------------------

    def _loop(self) -> None:
        while self._running.is_set():
            pcm = self.mic.get(timeout=0.2)
            if pcm is None or not self._running.is_set():
                continue
            if self.quiet():
                continue
            try:
                if self.languages and hasattr(self.stt, "transcribe_for_ears"):
                    heard = self.stt.transcribe_for_ears(pcm, self.mic.rate, self.languages)
                else:
                    text = self.stt.transcribe(pcm, self.mic.rate).strip()
                    heard = [(text, getattr(self.stt, "last_language", "") or "",
                              getattr(self.stt, "last_confidence", 0.0))] if text else []
            except Exception as e:  # never let a bad recording end the listening
                self._log(f"speech-to-text failed: {e}")
                continue
            if heard and self._running.is_set():
                self.hear_any(heard)

    def hear_any(self, heard: list[tuple]) -> str:
        """The transcription first; for a short word, also a second reading that may only be a yes, no or
        stop (it is primed with those words, so it can't be trusted with a whole new task).
        Each is (text, language) or (text, language, confidence)."""
        first, *others = heard
        kind = self.hear(*first)
        for text, language, *confidence in others:
            if kind != "ignored":
                break
            kind = self.hear(text, language, *confidence, short=True)
        return kind

    def hear(self, text: str, language: str = "", confidence: float = 0.0, short: bool = False) -> str:
        """Act on one thing you said. Returns what it was: answer, stop, redirect, refused or ignored.
        `confidence`: Whisper's (0 = sure); a yes heard less surely than YES_MIN_CONFIDENCE is ignored.
        `short`: a primed reading of a short word; only an answer or a stop counts."""
        addressed, rest = find_wake(text, self.wake_word)
        words = rest if addressed else text
        if self._expecting:
            answer = yes_or_no(words) if words else None
            if answer is True and getattr(self.stt, "never_sure", False):
                self._log(f"heard yes ({text}), but these ears can't say how sure they are: it needs the button")
                if self.on_unsure_yes:
                    self.on_unsure_yes()
                return "refused"
            if answer is True and confidence < YES_MIN_CONFIDENCE:
                self._log(f"maybe a yes ({text}), but not clear enough: say it again, or click")
                return "ignored"
            if answer is True and not self._accept_yes:
                self._log(f"heard yes ({text}), but spending money needs the Yes button")
                if self.on_refused_yes:
                    self.on_refused_yes()
                return "refused"
            if answer is not None:
                self._log(f"heard {'yes' if answer else 'no'}: {text}")
                self._expecting = False
                if self.on_answer:
                    self.on_answer(answer)
                return "answer"
            if addressed and rest and not short:  # "Rohit, open Safari instead": a no, and a new task
                self._expecting = False
                if self.on_answer:
                    self.on_answer(False)
                self._log(f"new task: {rest}")
                self.on_redirect(rest, heard_style(language, rest))
                return "redirect"
            self._log(f"heard, not an answer: {text}")
            return "ignored"
        if self.on_pause is not None and is_pause(words) and self.on_pause():
            self._log(f"heard wait: {text}")
            return "pause"
        if self.on_carry_on is not None and is_carry_on(words) and self.on_carry_on():
            self._log(f"heard carry on: {text}")
            return "carry on"
        if is_stop(words) or (addressed and not rest):
            self._log(f"heard stop: {text}")
            self.on_stop()
            return "stop"
        if self.on_choice is not None and not short and words and self.on_choice(words):
            self._log(f"heard which one: {text}")
            return "choice"
        if addressed and not short:
            self._log(f"new task: {rest}")
            self.on_redirect(rest, heard_style(language, rest))
            return "redirect"
        self._log(f"heard, not for me: {text}")
        return "ignored"

    def _log(self, line: str) -> None:
        if self.log:
            self.log(line)
