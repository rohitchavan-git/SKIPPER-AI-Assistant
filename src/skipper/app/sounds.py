"""His four sounds (Q18): listening, heard you, needs you, done. macOS's own, so nothing is downloaded."""

from __future__ import annotations

from .status import SOUNDS


def play(kind: str, on: bool = True) -> None:  # pragma: no cover - makes a sound
    if not on or kind not in SOUNDS:
        return
    try:
        from AppKit import NSSound

        s = NSSound.soundNamed_(SOUNDS[kind])
        if s is not None:
            s.setVolume_(0.35)  # under your music and his voice
            s.play()
    except Exception:
        pass
