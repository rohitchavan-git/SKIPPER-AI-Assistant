"""The orb: SKIPPER's face in the panel, after Siri's on macOS 27. A ball of dark glass with a wave of colour inside
that follows your voice while he listens and moves while he talks, and a ring of light that goes round while he thinks.

Only the geometry is here, in units of the orb's radius with the middle at (0, 0) and y up, so it can be tested and
drawn without a Mac; app/ui.py draws it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

CYAN, BLUE, VIOLET, PINK = (70, 214, 255), (58, 118, 255), (166, 92, 255), (255, 78, 148)
COLORS = (CYAN, BLUE, VIOLET, PINK)

LISTENING, SPEAKING, THINKING, WORKING, WAITING, RESTING = \
    "listening", "speaking", "thinking", "working", "waiting", "resting"
MODES = {"listening": LISTENING, "thinking": THINKING, "acting": WORKING, "guiding": WORKING, "asking": WAITING,
         "paused": WAITING}
REST = 0.10  # how high the wave is when nothing is going on
POINTS = 26  # along each ribbon
DOTS = 14  # in the thinking ring

# Each ribbon of the wave: its colour, how many waves it has, how fast it moves, where it starts, how tall it is
_RIBBONS = ((BLUE, 1.0, 2.3, 0.0, 0.95), (VIOLET, 1.35, -1.9, 1.7, 0.85), (CYAN, 1.7, 2.9, 3.1, 0.7),
            (PINK, 1.15, -2.6, 4.4, 0.75))


def mode(state: str, talking: bool = False) -> str:
    """What the orb shows for the panel's state. His voice wins, except over listening to you."""
    if talking and state != "listening":
        return SPEAKING
    return MODES.get(state, RESTING)


@dataclass(frozen=True)
class Ribbon:
    color: tuple[int, int, int]
    alpha: float
    points: tuple[tuple[float, float], ...]  # a closed outline


@dataclass(frozen=True)
class Spot:
    color: tuple[int, int, int]
    alpha: float
    x: float
    y: float
    r: float


@dataclass(frozen=True)
class Frame:
    scale: float  # the ball's size, 1 = as big as it gets
    glow: float  # the light around it, 0..1
    ribbons: tuple[Ribbon, ...]
    spots: tuple[Spot, ...]


class Orb:
    """One orb over time: hear() the microphone, step() the clock, frame() what to draw."""

    def __init__(self) -> None:
        self.mode = RESTING
        self.t = 0.0
        self.level = 0.0  # the microphone, 0..1
        self.height = REST  # of the wave, eased
        self.thinking = 0.0  # 0: the wave, 1: the ring
        self.scale = 0.94

    def hear(self, level: float) -> None:
        self.level = min(1.0, max(0.0, level))

    def _targets(self) -> tuple[float, float, float]:
        """(the wave's height, wave or ring, the ball's size) this moment is heading for."""
        t = self.t
        if self.mode == LISTENING:
            return 0.16 + 0.80 * self.level, 0.0, 0.94 + 0.06 * self.level
        if self.mode == SPEAKING:  # like syllables: two beats that don't line up
            beat = 0.5 + 0.3 * math.sin(t * 9.1) * math.sin(t * 2.3) + 0.2 * math.sin(t * 5.3)
            return 0.22 + 0.5 * beat, 0.0, 0.95
        if self.mode == THINKING:
            return 0.0, 1.0, 0.86
        if self.mode == WORKING:
            return 0.24 + 0.08 * math.sin(t * 2.2), 0.0, 0.92
        if self.mode == WAITING:
            return 0.17 + 0.05 * math.sin(t * 1.5), 0.0, 0.94
        return REST, 0.0, 0.94

    def step(self, dt: float) -> None:
        dt = min(max(dt, 0.0), 0.1)  # after a stall it goes on, it doesn't jump
        self.t += dt
        height, thinking, scale = self._targets()
        quick = 1 - math.exp(-dt * (22 if height > self.height else 9))  # up at once, down gently, as a voice does
        self.height += (height - self.height) * quick
        slow = 1 - math.exp(-dt * 8)
        self.thinking += (thinking - self.thinking) * slow
        self.scale += (scale - self.scale) * slow

    def snap(self) -> None:
        """Straight to where it's heading, for Reduce Motion."""
        self.height, self.thinking, self.scale = self._targets()

    @property
    def settled(self) -> bool:
        """At rest: nothing to draw again until something happens."""
        return self.mode == RESTING and abs(self.height - REST) < 0.01 and self.thinking < 0.02

    def frame(self) -> Frame:
        ribbons = []
        wave = 1 - self.thinking
        if wave > 0.02:
            for color, waves, speed, start, tall in _RIBBONS:
                top, bottom = [], []
                for i in range(POINTS + 1):
                    x = -1 + 2 * i / POINTS
                    ends = (1 - x * x) ** 2  # flat where it meets the glass
                    y = self.height * tall * ends * math.sin(waves * math.pi * x + speed * self.t + start)
                    thin = 0.035 * ends  # never thinner than a line
                    top.append((x * 0.92, y + thin))
                    bottom.append((x * 0.92, -0.45 * y - thin))
                ribbons.append(Ribbon(color, 0.62 * wave, tuple(top + bottom[::-1])))
        spots = []
        if self.thinking > 0.02:
            for i in range(DOTS):
                a = -self.t * 4.2 + i * 2 * math.pi / DOTS * 0.8
                tail = 1 - i / DOTS  # bright in front, fading behind
                place = i / DOTS * (len(COLORS) - 1)
                n = int(place)
                part = place - n
                color = tuple(round(p + (q - p) * part) for p, q in zip(COLORS[n], COLORS[n + 1]))
                spots.append(Spot(color, self.thinking * tail ** 1.4, 0.56 * math.cos(a), 0.56 * math.sin(a),
                                  0.05 + 0.08 * tail))
        glow = 0.0 if self.mode == RESTING else min(1.0, 0.35 + 0.65 * self.height)
        return Frame(self.scale, glow, tuple(ribbons), tuple(spots))
