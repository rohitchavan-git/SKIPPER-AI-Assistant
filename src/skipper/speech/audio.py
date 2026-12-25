"""Small audio helpers: PCM to WAV, and a command that plays a WAV file here."""

from __future__ import annotations

import io
import platform
import shutil
import wave


def pcm_to_wav(pcm: bytes, rate: int, channels: int = 1, width: int = 2) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def wav_player() -> tuple[list[str], dict[str, str]] | None:
    """(argv prefix, extra env) that plays a WAV file given as the last argument
    (or, on Windows, in SKIPPER_WAV). None if nothing here can play audio."""
    system = platform.system()
    if system == "Darwin" and shutil.which("afplay"):
        return ["afplay"], {}
    if system == "Windows":
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if ps:
            cmd = "(New-Object Media.SoundPlayer $env:SKIPPER_WAV).PlaySync()"
            return [ps, "-NoProfile", "-NonInteractive", "-Command", cmd], {"SKIPPER_WAV": ""}
        return None
    for argv in (["paplay"], ["aplay", "-q"], ["pw-play"], ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"]):
        if shutil.which(argv[0]):
            return argv, {}
    return None
