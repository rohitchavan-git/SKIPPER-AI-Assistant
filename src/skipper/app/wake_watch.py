"""Settings > Listen for the wake word: "Rohit, open Notes" with the panel closed, no button and no shortcut.

While it's on the microphone stays open. The voice detector picks out speech, and Whisper on this Mac reads it. Only
what starts or ends with the wake word goes any further; the rest is dropped at once: never logged, shown, saved or
sent. That's why it works only with ears on this Mac, never with a service that would get everything said in the room.

He doesn't listen while he's busy (his ears in speech/ears.py do that), while he's talking, or while the Mac is locked.
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from ..speech.patience import hear_out, patient
from ..wake import find_wake

CALLED_S = 6.0  # after "Rohit?" on its own, how long he waits for the request
DEAF_S = 12.0  # no sound at all from the microphone this long (it was unplugged, the Mac slept): open it again
RETRY_S = 15.0  # when the microphone can't be opened


def on_this_mac(stt) -> bool:
    """Do these ears read on the Mac itself?"""
    return bool(getattr(stt, "live_ok", False)) or str(getattr(stt, "name", "")).startswith(("mlx", "local"))


def locked() -> bool:
    """Is the screen locked, or another user's session in front? Nobody may talk to him then."""
    try:
        import Quartz

        s = Quartz.CGSessionCopyCurrentDictionary()
        return s is None or bool(s.get("CGSSessionScreenIsLocked")) or not s.get("kCGSSessionOnConsoleKey", True)
    except Exception:  # not a Mac
        return False


class WakeWatch:
    def __init__(self, cfg, make_mic: Callable, stt: Callable[[], object], hush: Callable[[], bool],
                 on_request: Callable[[str, str], None], on_called: Callable[[bool], None] = lambda on: None,
                 stop_waiting: Callable[[], bool] = lambda: False, note: Callable[[str], None] = lambda text: None,
                 log: Callable[[str], None] | None = None, on_working: Callable[[], None] = lambda: None,
                 is_locked: Callable[[], bool] = locked) -> None:
        self.cfg, self.make_mic, self.stt, self.hush = cfg, make_mic, stt, hush
        self.on_request = on_request  # (the request, the language Whisper heard)
        self.on_called = on_called  # True: you said only his name, he's listening; False: that's over
        self.stop_waiting = stop_waiting  # you clicked, to say that's all
        self.note, self.log = note, log or (lambda line: None)
        self.on_working = on_working  # the microphone worked here
        self.is_locked = is_locked
        self.called_s, self.deaf_s, self.retry_s = CALLED_S, DEAF_S, RETRY_S
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sound_at = 0.0
        self._resting = True  # the microphone is muted

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if not self.running:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="skipper-wake", daemon=True)
            self._thread.start()

    def close(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t is not threading.current_thread():
            t.join(timeout=3)

    # ---- listening -------------------------------------------------------------------------

    def _run(self) -> None:
        told = False
        while not self._stop.is_set():
            try:
                stt = self.stt()
                if not on_this_mac(stt):
                    self.note("I listen for my name only when your voice is understood on this Mac (Settings).")
                    self.log("wake word: off, the ears aren't on this Mac")
                    return
                load = getattr(stt, "load", None)
                if load is not None:
                    load()
                self._listen()
                told = False
            except Exception as e:  # no microphone, no permission, the model isn't there yet: say so once
                self.log(f"wake word: {type(e).__name__}: {e}")
                if not told:
                    told = True
                    self.note(f"I can't listen for my name: {e}")
                self._stop.wait(self.retry_s)

    def _heard_level(self, value: float) -> None:
        self._sound_at = time.monotonic()

    def _quiet(self) -> bool:
        return self._stop.is_set() or self.hush() or self.is_locked()

    def _listen(self) -> None:
        """One microphone, until it's closed or goes deaf."""
        mic = self.make_mic(self._heard_level)
        mic.start()
        self.log(f"wake word: listening for {self.cfg.wake_word}")
        try:
            self._resting = True
            while not self._stop.is_set():
                if self._quiet():
                    if not self._resting:
                        mic.mute()
                        self._resting = True
                    self._stop.wait(0.1)
                    continue
                if self._resting:
                    mic.unmute()
                    self._resting = False
                    self._sound_at = time.monotonic()
                pcm = mic.get(timeout=0.2)
                if pcm is None:
                    if time.monotonic() - self._sound_at > self.deaf_s:
                        self.log("wake word: nothing from the microphone, opening it again")
                        return
                    continue
                if not self._quiet():  # he may have started talking meanwhile: not to himself
                    self._hear(mic, pcm)
        finally:
            mic.stop()

    def _read(self, pcm: bytes, mic) -> tuple[str, str]:
        stt = self.stt()
        if not on_this_mac(stt):  # you switched his ears to a service: nothing of the room goes there
            return "", ""
        text = stt.transcribe(pcm, mic.rate).strip()  # type: ignore[attr-defined]
        return text, getattr(stt, "last_language", "") or ""

    def _hear(self, mic, pcm: bytes) -> None:
        def for_him(said: str) -> str | None:
            addressed, request = find_wake(said, self.cfg.wake_word)
            return request if addressed else None

        def read(audio: bytes) -> tuple[str, str]:
            return self._read(audio, mic)

        try:
            if patient(self.cfg):
                text, language = hear_out(mic, read, pcm, for_him, stopped=self._quiet)
            else:
                text, language = read(pcm)
            request = for_him(text) if text else None
            if request is None or self._quiet():
                return  # not for him: gone
            self.on_working()
            if not request:
                request, language = self._wait_for_request(mic, read)
        except Exception as e:  # one bad recording never ends the listening
            self.log(f"wake word: {type(e).__name__}")
            return
        if request and not self._quiet():
            mic.mute()
            self._resting = True  # opened again, fresh, once he's done
            self.on_request(request, language)

    def _wait_for_request(self, mic, read) -> tuple[str, str]:
        """You said only "Rohit?": he shows he's listening, and takes the next thing you say."""
        self.on_called(True)
        try:
            until = time.monotonic() + self.called_s
            while not self._quiet() and not self.stop_waiting():
                pcm = mic.get(timeout=0.1)
                if pcm is not None:
                    text, language = hear_out(mic, read, pcm, stopped=self._quiet) if patient(self.cfg) else read(pcm)
                    addressed, rest = find_wake(text, self.cfg.wake_word)
                    return (rest if addressed else text), language
                if time.monotonic() > until and not getattr(mic, "talking", False):
                    break
            return "", ""
        finally:
            self.on_called(False)
