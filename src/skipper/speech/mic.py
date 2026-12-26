"""The microphone: audio frames -> VAD -> whole utterances in a queue.

Runs in its own thread so it keeps listening while he thinks and talks.
`muted` throws audio away (so he does not hear himself through the
speakers); `on_speech_start` fires the moment you start talking, which is how
barge-in stops him mid-sentence.
"""

from __future__ import annotations

import queue
import threading
from typing import Callable

from .vad import EnergyVAD, rms_db

RATE = 16000
FRAME_MS = 30


class MicUnavailable(RuntimeError):
    pass


_opening = threading.Lock()
_open_now = [0]  # microphones open in this process: the list of devices is only read again when there are none


def _refresh_devices(sd) -> None:
    """PortAudio lists the devices once, when SKIPPER starts. Earphones connected or gone since then would leave him
    listening to the wrong microphone, or to none, until he's restarted."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:  # an old list is better than no microphone
        pass


class Utterance(bytes):
    """One thing you said. It carries how much speech it holds: by the time it's read, the voice detector may be
    counting the next one."""

    spoken_ms: float = 0.0


class Microphone:
    peak_db = -120.0  # the loudest it has heard: -120 is no signal at all, not a quiet room

    def __init__(
        self,
        rate: int = RATE,
        device: int | str | None = None,
        on_speech_start: Callable[[], None] | None = None,
        boost_db: Callable[[], float] | None = None,
        on_level: Callable[[float], None] | None = None,
        on_so_far: Callable[[bytes, float, bool], None] | None = None,
    ) -> None:
        try:
            import sounddevice as sd
        except ImportError as e:  # also raised when PortAudio itself is missing
            raise MicUnavailable("the microphone needs sounddevice: pip install 'skipper-ai-assistant[voice]'") from e
        self.sd = sd
        self.rate = rate
        self.device = device
        self.on_speech_start = on_speech_start
        self.boost_db = boost_db
        self.on_level = on_level  # 0..1 for every frame heard, for a level meter
        # what you have said so far, how much speech it holds (ms), and whether you are pausing: speech/live.py
        self.on_so_far = on_so_far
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
        with _opening:
            if not _open_now[0]:
                _refresh_devices(self.sd)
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
                self._stream = None
                raise MicUnavailable(f"could not open the microphone: {e}") from e
            _open_now[0] += 1
        self.vad.offers = self.on_so_far is not None
        self._running.set()
        self._thread = threading.Thread(target=self._loop, name="skipper-mic", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running.clear()
        stream, self._stream = self._stream, None
        if stream is not None:
            with _opening:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
                _open_now[0] -= 1
        thread = getattr(self, "_thread", None)
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1)

    def take(self) -> bytes:
        """After stop(): what was being said when you stopped, b"" if nothing."""
        return self.vad.take()

    @property
    def talking(self) -> bool:
        """You're saying something now, or said something nobody has read yet."""
        return self.vad.active or not self.utterances.empty()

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
            self.peak_db = max(self.peak_db, rms_db(frame))
            if self.on_level is not None:
                try:
                    self.on_level(level(frame))
                except Exception:
                    pass
            self.vad.boost_db = self.boost_db() if self.boost_db else 0.0
            for kind, pcm in self.vad.push(frame):
                if kind == "start" and self.on_speech_start:
                    try:
                        self.on_speech_start()
                    except Exception:
                        pass
                elif kind == "end":
                    utterance = Utterance(pcm)
                    utterance.spoken_ms = self.vad.spoken_ms
                    self.utterances.put(utterance)
                elif kind == "so_far" and self.on_so_far is not None:
                    try:
                        self.on_so_far(pcm, self.vad.spoken_ms, self.vad.paused)
                    except Exception:
                        pass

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


def level(pcm: bytes) -> float:
    """0 (silence, -60 dB) to 1 (loud, -10 dB): how tall to draw the waveform."""
    return min(1.0, max(0.0, (rms_db(pcm) + 60.0) / 50.0))


def input_device_name(device: int | str | None = None) -> str | None:
    try:
        import sounddevice as sd

        info = sd.query_devices(device, kind="input")
        return str(info.get("name")) if info else None
    except Exception:
        return None
