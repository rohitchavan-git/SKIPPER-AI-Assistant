"""Energy voice activity detection with an adaptive noise floor. Pure Python.

Speech is any stretch louder than the room's noise floor by `margin_db`
(and above `min_db`). The floor follows the room while nobody is talking:
quickly down, slowly up, so a fan or hum is learned and ignored. An
utterance opens after `start_ms` of speech, keeps `preroll_ms` of audio from
before it opened (so the first syllable is not clipped) and closes after
`hangover_ms` of quiet. Same approach as freefall's EnergyVAD, written for
16-bit mono PCM.
"""

from __future__ import annotations

import array
import math
from collections import deque
from dataclasses import dataclass, field


def rms_db(pcm: bytes) -> float:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if not samples:
        return -120.0
    power = sum(s * s for s in samples) / len(samples)
    return -120.0 if power <= 0 else 20 * math.log10(math.sqrt(power) / 32768.0)


@dataclass
class EnergyVAD:
    rate: int = 16000
    margin_db: float = 12.0
    min_db: float = -50.0
    start_ms: float = 120.0
    hangover_ms: float = 700.0
    preroll_ms: float = 300.0
    min_utterance_ms: float = 350.0
    max_utterance_s: float = 25.0
    noise_db: float = -60.0
    boost_db: float = 0.0  # extra margin, e.g. while she is talking (barge-in)
    _active: bool = False
    _voiced_ms: float = 0.0
    _silent_ms: float = 0.0
    _utter_ms: float = 0.0
    _buf: bytearray = field(default_factory=bytearray)
    _pre: deque = field(default_factory=deque)
    _pre_ms: float = 0.0

    def reset(self) -> None:
        self._active = False
        self._voiced_ms = self._silent_ms = self._utter_ms = self._pre_ms = 0.0
        self._buf = bytearray()
        self._pre.clear()

    @property
    def active(self) -> bool:
        return self._active

    def threshold(self) -> float:
        return max(self.noise_db + self.margin_db, self.min_db) + self.boost_db

    def push(self, pcm: bytes) -> list[tuple[str, bytes]]:
        """Feed audio. Returns events: ("start", b"") when speech opens and
        ("end", utterance) when it closes."""
        if not pcm:
            return []
        ms = len(pcm) / 2 / self.rate * 1000
        db = rms_db(pcm)
        voiced = db >= self.threshold()
        events: list[tuple[str, bytes]] = []
        if not self._active:
            if not voiced:
                # Learn the room: fall fast, rise slowly.
                k = 0.2 if db < self.noise_db else 0.01
                self.noise_db += k * (db - self.noise_db)
            self._pre.append(pcm)
            self._pre_ms += ms
            while self._pre and self._pre_ms - len(self._pre[0]) / 2 / self.rate * 1000 >= self.preroll_ms + self.start_ms:
                self._pre_ms -= len(self._pre.popleft()) / 2 / self.rate * 1000
            self._voiced_ms = self._voiced_ms + ms if voiced else 0.0
            if self._voiced_ms >= self.start_ms:
                self._active = True
                self._buf = bytearray(b"".join(self._pre))
                self._utter_ms = self._pre_ms
                self._pre.clear()
                self._pre_ms = 0.0
                self._silent_ms = 0.0
                events.append(("start", b""))
            return events
        self._buf += pcm
        self._utter_ms += ms
        self._silent_ms = 0.0 if voiced else self._silent_ms + ms
        if self._silent_ms >= self.hangover_ms or self._utter_ms >= self.max_utterance_s * 1000:
            speech_ms = self._utter_ms - self._silent_ms
            utterance = bytes(self._buf)
            self.reset()
            if speech_ms >= self.min_utterance_ms:
                events.append(("end", utterance))
        return events
