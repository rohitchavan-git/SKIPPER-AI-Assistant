"""Writing down what you say while you are still saying it.

The microphone offers what you have said so far at your pauses (speech/vad.py). Each offer is read
by Whisper in this thread, newest first: older offers that were never started are dropped, since
Whisper takes the same ~1.5 s however short the audio is. Every reading goes to `on_partial`, which
shows your words and may open the app you named (opening.py).

When you finish, `final()` gives the whole sentence. A reading that already holds all your speech
(the one made at the pause after your last word, usually) is used as it is, instead of reading
everything again.
"""

from __future__ import annotations

import threading
from typing import Callable

MIN_OFFER_S = 0.8  # Whisper makes things up from less
COVERS_MS = 150.0  # a reading that missed less speech than this stands for the whole


class LiveTranscriber:
    def __init__(self, stt, rate: int, on_partial: Callable[[str, str, bool], None] | None = None) -> None:
        self.stt, self.rate, self.on_partial = stt, rate, on_partial
        self._cond = threading.Condition()
        self._offer: tuple[bytes, float, bool] | None = None  # (audio, speech in it in ms, at a pause), not read yet
        self._busy = False
        self._finishing = False  # final() is at work: what you say now belongs to the next piece
        self._best: tuple[float, str, str] | None = None  # (speech covered, text, language)
        self._closed = False
        self.readings = 0  # how many times Whisper ran, for tests and the log
        self._thread = threading.Thread(target=self._run, name="skipper-live", daemon=True)
        self._thread.start()

    def offer(self, pcm: bytes, spoken_ms: float, at_pause: bool = True) -> None:
        """From the microphone's thread: what you have said so far, and whether you were pausing
        (else it may end in the middle of a word). Returns at once."""
        if len(pcm) / 2 / self.rate < MIN_OFFER_S:
            return
        with self._cond:
            if not self._closed and not self._finishing:
                self._offer = (pcm, spoken_ms, at_pause)
                self._cond.notify_all()

    def _read(self, pcm: bytes) -> tuple[str, str]:
        self.readings += 1
        text = self.stt.transcribe(pcm, self.rate).strip()
        return text, getattr(self.stt, "last_language", "") or ""

    def _run(self) -> None:
        while True:
            with self._cond:
                while self._offer is None and not self._closed:
                    self._cond.wait()
                if self._closed:
                    return
                (pcm, spoken, at_pause), self._offer = self._offer, None
                self._busy = True
            text = language = ""
            try:
                text, language = self._read(pcm)
                if text and self.on_partial is not None and not self._closed:
                    self.on_partial(text, language, at_pause)  # before final() goes on: it waits while busy
            except Exception:  # a failed early reading only costs the head start
                pass
            with self._cond:
                self._busy = False
                if text and (self._best is None or spoken >= self._best[0]):
                    self._best = (spoken, text, language)
                self._cond.notify_all()

    def final(self, pcm: bytes, spoken_ms: float, timeout: float = 15.0) -> tuple[str, str]:
        """The whole of what you said: (text, language). Then ready for the next sentence."""
        self._finishing = True
        try:
            return self._final(pcm, spoken_ms, timeout)
        finally:
            self._finishing = False

    def _final(self, pcm: bytes, spoken_ms: float, timeout: float) -> tuple[str, str]:
        with self._cond:
            covered = lambda: self._offer is not None and self._offer[1] >= spoken_ms - COVERS_MS  # noqa: E731
            self._cond.wait_for(lambda: not self._busy and not covered() or self._closed, timeout)
            self._offer = None
            best, self._best = self._best, None
            if best is not None and best[0] >= spoken_ms - COVERS_MS:
                return best[1], best[2]
            self._busy = True  # no early reading may start while this one runs
        try:
            return self._read(pcm)
        finally:
            with self._cond:
                self._busy = False
                self._cond.notify_all()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._offer = None
            self._cond.notify_all()
