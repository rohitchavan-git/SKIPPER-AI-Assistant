"""Energy voice activity detection with an adaptive noise floor. Pure Python.

Speech is any stretch louder than the room's noise floor by `margin_db`
(and above `min_db`). The floor follows the room while nobody is talking:
quickly down, slowly up, so a fan or hum is learned and ignored. An
utterance opens after `start_ms` of speech, keeps `preroll_ms` of audio from
before it opened (so the first syllable is not clipped) and closes after
`hangover_ms` of quiet. Works on 16-bit mono PCM.

A room that is already loud when the microphone opens (a fan, an AC) would otherwise count as speech that never
ends. So `steady_ms` of sound that hardly changes, which speech never does, is taken as the room instead.

With `offers` on, it also hands out what has been said so far, before you finish: ("so_far", audio)
at each pause of `pause_ms` inside an utterance, and once after `first_offer_ms` of talking without
one. `spoken_ms` says how much speech the utterance (or the one just ended) holds, so a reading of
an offer can stand in for the whole when nothing was said after it (speech/live.py).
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
    min_db: float = -56.0  # a quiet voice, or one across the room, in a quiet room
    start_ms: float = 120.0
    hangover_ms: float = 700.0
    loud_room_db: float = -42.0  # in a room louder than this, Whisper misreads the word a pause follows, so a
    loud_room_ms: float = 700.0  # ... sentence gets this much longer before it counts as over
    preroll_ms: float = 300.0
    min_utterance_ms: float = 350.0
    max_utterance_s: float = 25.0
    noise_db: float = -60.0
    boost_db: float = 0.0  # extra margin, e.g. while he is talking (barge-in)
    steady_ms: float = 900.0
    steady_db: float = 5.0  # steady: the loudest and the quietest frame this close together
    steady_max_db: float = -30.0  # louder than this is never taken for the room
    offers: bool = False  # hand out ("so_far", audio) while you are still talking
    pause_ms: float = 300.0
    first_offer_ms: float = 1600.0
    spoken_ms: float = 0.0  # speech in the current utterance, or in the one that just ended
    _offered: bool = False  # this utterance has had an offer already
    paused: bool = False  # you are pausing, and the offer for this pause was made
    _active: bool = False
    _voiced_ms: float = 0.0
    _silent_ms: float = 0.0
    _utter_ms: float = 0.0
    _buf: bytearray = field(default_factory=bytearray)
    _pre: deque = field(default_factory=deque)
    _pre_ms: float = 0.0
    _levels: deque = field(default_factory=deque)  # how loud the last steady_ms were, while you talk

    def reset(self) -> None:
        self._active = False
        self._voiced_ms = self._silent_ms = self._utter_ms = self._pre_ms = 0.0
        self._buf = bytearray()
        self._pre.clear()
        self._levels.clear()

    def take(self) -> bytes:
        """What has been said so far if speech has started (b"" if not), and start over. For when
        you say you're done before the pause that would end the sentence."""
        pcm = bytes(self._buf) if self._active else b""
        self.reset()
        return pcm

    @property
    def active(self) -> bool:
        return self._active

    def hangover(self) -> float:
        return self.hangover_ms + (self.loud_room_ms if self.noise_db > self.loud_room_db else 0.0)

    def threshold(self) -> float:
        return max(self.noise_db + self.margin_db, self.min_db) + self.boost_db

    def _is_the_room(self, db: float, ms: float) -> bool:
        self._levels.append(db)
        if len(self._levels) * ms < self.steady_ms:
            return False
        steady = (max(self._levels) - min(self._levels) <= self.steady_db and db >= self.threshold()
                  and max(self._levels) <= self.steady_max_db)
        if not steady:
            self._levels.popleft()
        return steady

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
                self.spoken_ms = self._voiced_ms
                self._offered = self.paused = False
                self._buf = bytearray(b"".join(self._pre))
                self._utter_ms = self._pre_ms
                self._pre.clear()
                self._pre_ms = 0.0
                self._silent_ms = 0.0
                events.append(("start", b""))
            return events
        self._buf += pcm
        self._utter_ms += ms
        if self._is_the_room(db, ms):
            self.noise_db = sum(self._levels) / len(self._levels)
            self._levels.clear()
            if self.spoken_ms - self.steady_ms < self.start_ms + self.preroll_ms:  # it was never you
                self.reset()
                return events
            self._silent_ms = max(self._silent_ms, self.steady_ms)  # you stopped when the steady sound was left
            voiced = False
        if voiced:
            self._silent_ms = 0.0
            self.spoken_ms += ms
            self.paused = False
        else:
            self._silent_ms += ms
        if self.offers and self._silent_ms < self.hangover():
            pause = not self.paused and self._silent_ms >= self.pause_ms
            first = not self._offered and voiced and self.spoken_ms >= self.first_offer_ms
            if pause or first:
                self.paused = self.paused or pause
                self._offered = True
                events.append(("so_far", bytes(self._buf)))
        if self._silent_ms >= self.hangover() or self._utter_ms >= self.max_utterance_s * 1000:
            speech_ms = self._utter_ms - self._silent_ms
            utterance = bytes(self._buf)
            self.reset()
            if speech_ms >= self.min_utterance_ms:
                events.append(("end", utterance))
        return events
