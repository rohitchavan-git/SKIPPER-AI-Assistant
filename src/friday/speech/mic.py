"""The microphone: audio frames -> VAD -> whole utterances in a queue.

Runs in its own thread so it keeps listening while she thinks and talks.
`muted` throws audio away (so she does not hear herself through the
speakers); `on_speech_start` fires the moment you start talking, which is how
barge-in stops her mid-sentence.
"""

from __future__ import annotations

import queue
import threading
from typing import Callable

from .vad import EnergyVAD

RATE = 16000
FRAME_MS = 30


class MicUnavailable(RuntimeError):
    pass


class Microphone:
    def __init__(
        self,
        rate: int = RATE,
        device: int | str | None = None,
        on_speech_start: Callable[[], None] | None = None,
        boost_db: Callable[[], float] | None = None,
    ) -> None:
        try:
            import sounddevice as sd
        except ImportError as e:  # also raised when PortAudio itself is missing
            raise MicUnavailable("the microphone needs sounddevice: pip install 'friday-assistant[voice]'") from e
        self.sd = sd
        self.rate = rate
        self.device = device
        self.on_speech_start = on_speech_start
        self.boost_db = boost_db
        self.vad = EnergyVAD(rate=rate)
        self.utterances: queue.Queue[bytes] = queue.Queue()
        self.muted = threading.Event()
        self._frames: queue.Queue[bytes] = queue.Queue(maxsize=400)
        self._stream = None
        self._running = threading.Event()
        self._reset = threading.Event()  # the VAD is reset by its own thread, never from outside

    def _callback(self, indata, frames, time_info, status) -> None:
        try:
            self._frames.put_nowait(bytes(indata))
        except queue.Full:
            pass

    def start(self) -> None:
        try:
            self._stream = self.sd.RawInputStream(
                samplerate=self.rate,
                channels=1,
                dtype="int16",
                blocksize=int(self.rate * FRAME_MS / 1000),
                device=self.device,
                callback=self._callback,
            )
            self._stream.start()
        except Exception as e:
            raise MicUnavailable(f"could not open the microphone: {e}") from e
        self._running.set()
        threading.Thread(target=self._loop, name="friday-mic", daemon=True).start()

    def stop(self) -> None:
        self._running.clear()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass

    def _loop(self) -> None:
        while self._running.is_set():
            try:
                frame = self._frames.get(timeout=0.2)
            except queue.Empty:
                continue
            if self._reset.is_set():
                self._reset.clear()
                self.vad.reset()
            if self.muted.is_set():
                self._reset.set()
                continue
            self.vad.boost_db = self.boost_db() if self.boost_db else 0.0
            for kind, pcm in self.vad.push(frame):
                if kind == "start" and self.on_speech_start:
                    try:
                        self.on_speech_start()
                    except Exception:
                        pass
                elif kind == "end":
                    self.utterances.put(pcm)

    def mute(self) -> None:
        self.muted.set()

    def unmute(self) -> None:
        """Start listening fresh: forget anything heard while muted."""
        self.clear()
        self.muted.clear()

    def clear(self) -> None:
        for q in (self._frames, self.utterances):
            while True:
                try:
                    q.get_nowait()
                except queue.Empty:
                    break
        self._reset.set()

    def get(self, timeout: float | None = None) -> bytes | None:
        try:
            return self.utterances.get(timeout=timeout)
        except queue.Empty:
            return None


def input_device_name(device: int | str | None = None) -> str | None:
    try:
        import sounddevice as sd

        info = sd.query_devices(device, kind="input")
        return str(info.get("name")) if info else None
    except Exception:
        return None
