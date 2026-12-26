"""His voice.

Engines (`--tts`):
  system              the computer's own voice, no key, no network
                      (macOS `say`, Linux espeak-ng/espeak, Windows SAPI)
  openai[:<voice>]    OpenAI gpt-4o-mini-tts, told to sound like a calm Indian English AI
  elevenlabs[:<id>]   ElevenLabs, any voice id (eleven_flash_v2_5, low latency)
  sarvam[:<speaker>]  Sarvam bulbul:v3, for Hindi, Marathi and other Indian languages
  screen              no audio: his replies appear as text in a caption on
                      screen (macOS; elsewhere text in the terminal only)
  off                 print only

`Speaker` speaks sentences in order while the model is still writing the
rest. It runs two threads: one turns text into audio (for cloud voices,
the network call for sentence two happens while sentence one plays), one
plays. `stop()` silences him at once and drops everything queued.
"""

from __future__ import annotations

import base64
import os
import platform
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Protocol

from ..config import Config, setting, split_spec
from .audio import pcm_to_wav, wav_player

SKIPPER_STYLE = (
    "Voice of a personal AI assistant, a man: calm, warm and confident, with a light Indian English accent. "
    "Brisk and clear, with a hint of dry wit. Never theatrical."
)


class TTSUnavailable(RuntimeError):
    pass


class Clip(Protocol):
    def play(self) -> None: ...
    def stop(self) -> None: ...
    def discard(self) -> None: ...


class SilentClip:
    def play(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def discard(self) -> None:
        pass


class ProcessClip:
    """Plays by running a command (a voice reading stdin, or a player on a file)."""

    def __init__(self, argv: list[str], stdin_text: str | None = None, env: dict[str, str] | None = None,
                 cleanup: Path | None = None) -> None:
        self.argv = argv
        self.stdin_text = stdin_text
        self.env = env
        self.cleanup = cleanup
        self._proc: subprocess.Popen | None = None
        self._stopped = False
        self._lock = threading.Lock()

    def play(self) -> None:
        with self._lock:
            if self._stopped:
                return
            env = {**os.environ, **self.env} if self.env else None
            self._proc = subprocess.Popen(
                self.argv,
                stdin=subprocess.PIPE if self.stdin_text is not None else subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
        if self.stdin_text is not None and self._proc.stdin:
            try:
                self._proc.stdin.write(self.stdin_text.encode("utf-8"))
                self._proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
        self._proc.wait()

    def stop(self) -> None:
        with self._lock:
            self._stopped = True
            proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()

    def discard(self) -> None:
        if self.cleanup:
            try:
                self.cleanup.unlink(missing_ok=True)
            except OSError:
                pass


class Engine(Protocol):
    name: str

    def prepare(self, text: str) -> Clip: ...


# ---- engines -----------------------------------------------------------


def parse_say_voices(listing: str) -> list[tuple[str, str]]:
    """[(name, locale)] from the output of `say -v ?`. Depending on the terminal's
    locale a name reads "Moira" or "Moira (English (Ireland))"."""
    voices = []
    for line in listing.splitlines():
        m = re.match(r"^(.+?)\s+([a-z]{2,3}[_-][A-Za-z0-9]+)\s+#", line)
        if m:
            voices.append((m.group(1).strip(), m.group(2)))
    return voices


def voice_base(name: str) -> str:
    """"Moira (English (Ireland))" -> "Moira", the name `say -v` takes in any locale."""
    return re.sub(r"\s*\(.*\)\s*$", "", name).strip()


def mac_voices() -> list[tuple[str, str]]:
    """[(name, locale)] installed on this Mac."""
    if not shutil.which("say"):
        return []
    out = subprocess.run(["say", "-v", "?"], capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
    return parse_say_voices(out)


# His usual voice on a Mac, the first one installed: Rishi (Indian English, a man's voice), else Daniel
# (British English, installed on most Macs).
MAC_VOICES = ("Rishi", "Daniel")


# Voices for Settings > Voice: these languages, without macOS's joke voices
VOICE_PLACES = {"en_IN": "English, India", "en_GB": "English, UK", "en_US": "English, US", "en_AU": "English, Australia",
                "en_IE": "English, Ireland", "en_ZA": "English, South Africa", "hi_IN": "Hindi", "mr_IN": "Marathi"}
_JOKES = {"Albert", "Bad News", "Bahh", "Bells", "Boing", "Bubbles", "Cellos", "Fred", "Good News", "Jester", "Junior",
          "Kathy", "Organ", "Ralph", "Superstar", "Trinoids", "Whisper", "Wobble", "Zarvox"}


def voices_to_pick(voices: list[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """(what you see, the --tts value) for the voices on this Mac, the Indian ones first."""
    places, seen, out = list(VOICE_PLACES), set(), []
    for name, place in sorted(((voice_base(n), p.replace("-", "_")) for n, p in voices),
                              key=lambda v: (places.index(v[1]) if v[1] in places else 99, v[0])):
        if place not in VOICE_PLACES or name in _JOKES or name in seen:
            continue
        seen.add(name)
        out.append((f"{name} ({VOICE_PLACES[place]})", f"system:{name}"))
    return tuple(out)


class SystemVoice:
    name = "system"

    def __init__(self, voice: str = "", rate: int = 0) -> None:
        self.system = platform.system()
        self.voice = voice
        self.rate = rate
        if self.system == "Darwin":
            if not shutil.which("say"):
                raise TTSUnavailable("macOS `say` is missing")
            if not voice:
                names = {voice_base(n) for n, _ in mac_voices()}
                self.voice = next((v for v in MAC_VOICES if v in names), "")
            self.argv = ["say"] + (["-v", self.voice] if self.voice else []) + (["-r", str(rate)] if rate else []) + ["-f", "-"]
        elif self.system == "Windows":
            ps = shutil.which("powershell") or shutil.which("pwsh")
            if not ps:
                raise TTSUnavailable("PowerShell is missing")
            pick = f"$s.SelectVoice('{voice}');" if re.fullmatch(r"[\w ().-]+", voice or "") else ""
            rate_cmd = f"$s.Rate={max(-10, min(10, (rate - 175) // 20))};" if rate else ""
            cmd = ("Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                   f"{pick}{rate_cmd}$s.Speak([Console]::In.ReadToEnd())")
            self.argv = [ps, "-NoProfile", "-NonInteractive", "-Command", cmd]
        else:
            exe = shutil.which("espeak-ng") or shutil.which("espeak")
            if not exe:
                raise TTSUnavailable("install espeak-ng (sudo apt install espeak-ng) or use --tts openai")
            self.argv = [exe, "--stdin"] + (["-v", voice] if voice else ["-v", "en-gb"]) + (["-s", str(rate)] if rate else [])

    def describe(self) -> str:
        return f"system voice{f' ({self.voice})' if self.voice else ''}"

    def prepare(self, text: str) -> Clip:
        return ProcessClip(self.argv, stdin_text=text)


class _WavEngine:
    """Shared by cloud voices: fetch audio, save it as a temporary WAV, play it."""

    def __init__(self) -> None:
        player = wav_player()
        if not player:
            raise TTSUnavailable("no audio player found (afplay, paplay, aplay or ffplay)")
        self.player, self.player_env = player
        import httpx

        self.http = httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))

    def _clip(self, wav: bytes) -> Clip:
        fd, path = tempfile.mkstemp(prefix="skipper-", suffix=".wav")
        with os.fdopen(fd, "wb") as f:
            f.write(wav)
        if "SKIPPER_WAV" in self.player_env:
            return ProcessClip(self.player, env={"SKIPPER_WAV": path}, cleanup=Path(path))
        return ProcessClip(self.player + [path], cleanup=Path(path))


class OpenAIVoice(_WavEngine):
    name = "openai"

    def __init__(self, voice: str = "", api_key: str | None = None) -> None:
        if not api_key:
            raise TTSUnavailable("set OPENAI_API_KEY to use the OpenAI voice")
        super().__init__()
        self.voice = voice or "ash"  # a man's voice
        self.key = api_key
        self.model = setting("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")

    def describe(self) -> str:
        return f"OpenAI {self.model} ({self.voice})"

    def prepare(self, text: str) -> Clip:
        body = {"model": self.model, "voice": self.voice, "input": text, "response_format": "wav"}
        if "tts-1" not in self.model:
            body["instructions"] = SKIPPER_STYLE
        r = self.http.post("https://api.openai.com/v1/audio/speech", json=body,
                           headers={"Authorization": f"Bearer {self.key}"})
        if r.status_code != 200:
            raise RuntimeError(f"OpenAI voice: HTTP {r.status_code}")
        return self._clip(r.content)


class ElevenLabsVoice(_WavEngine):
    name = "elevenlabs"
    RATE = 24000

    def __init__(self, voice: str = "", api_key: str | None = None) -> None:
        if not api_key:
            raise TTSUnavailable("set ELEVENLABS_API_KEY to use ElevenLabs")
        super().__init__()
        self.voice = voice or "pNInz6obpgDQGcFmaJgB"  # Adam, a stock voice; pick your own in the ElevenLabs voice library
        self.key = api_key
        self.model = setting("ELEVENLABS_MODEL", "eleven_flash_v2_5")

    def describe(self) -> str:
        return f"ElevenLabs {self.model} ({self.voice})"

    def prepare(self, text: str) -> Clip:
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice}"
        r = self.http.post(url, params={"output_format": f"pcm_{self.RATE}"},
                           json={"text": text, "model_id": self.model}, headers={"xi-api-key": self.key})
        if r.status_code != 200:
            raise RuntimeError(f"ElevenLabs voice: HTTP {r.status_code}")
        return self._clip(pcm_to_wav(r.content, self.RATE))


class SarvamVoice(_WavEngine):
    """Hindi, Marathi and other Indian languages, and Indian English (#19). Each sentence is spoken in the
    language it is written in; one it doesn't speak goes to the system voice (FallbackVoice)."""

    name = "sarvam"

    def __init__(self, voice: str = "", api_key: str | None = None, reply_language: str = "") -> None:
        from .sarvam import NO_KEY, VOICE_MODEL

        if not api_key:
            raise TTSUnavailable(NO_KEY)
        super().__init__()
        self.voice = voice.lower() or "shubh"
        self.key = api_key
        self.reply_language = reply_language
        self.model = setting("SARVAM_TTS_MODEL", VOICE_MODEL)

    def describe(self) -> str:
        return f"Sarvam {self.model} ({self.voice})"

    def prepare(self, text: str) -> Clip:
        from .sarvam import API, problem, voice_language

        language = voice_language(text, self.reply_language)
        if not language:
            raise RuntimeError("Sarvam's voice doesn't speak this language")
        body = {"text": text, "language_code": language, "model": self.model, "speaker": self.voice,
                "output_audio_codec": "wav", "enable_preprocessing": True}  # numbers and dates read as words
        r = self.http.post(f"{API}/text-to-speech", json=body, headers={"api-subscription-key": self.key})
        if r.status_code != 200:
            raise RuntimeError(problem(r))
        return self._clip(base64.b64decode(r.json()["audios"][0]))


class NoVoice:
    name = "off"

    def describe(self) -> str:
        return "no voice (text only)"

    def prepare(self, text: str) -> Clip:
        return SilentClip()


class CaptionClip:
    """Puts one sentence in the caption bubble. Returns at once: the bubble keeps
    it up long enough to read, so nothing waits on it (the microphone included)."""

    def __init__(self, captions, text: str) -> None:
        self.captions = captions
        self.text = text

    def play(self) -> None:
        self.captions.show(self.text)

    def stop(self) -> None:
        pass

    def discard(self) -> None:
        pass


class ScreenText:
    """No audio: his replies appear as text on screen (see screen/caption.py)."""

    name = "screen"

    def __init__(self, captions=None, name: str = "SKIPPER") -> None:
        if captions is None:
            from ..screen.caption import Captions

            captions = Captions(name)
        self.captions = captions

    def describe(self) -> str:
        return "no audio, his replies appear as text on screen"

    def prepare(self, text: str) -> Clip:
        return CaptionClip(self.captions, text)


class TerminalText(NoVoice):
    name = "screen"

    def describe(self) -> str:
        return "no audio, text in the terminal (on-screen text is macOS only for now)"


class FallbackVoice:
    """A cloud voice that falls back to the system voice when a request fails."""

    def __init__(self, primary: Engine, fallback: Engine | None, on_error: Callable[[str], None]) -> None:
        self.primary = primary
        self.fallback = fallback
        self.on_error = on_error
        self.name = primary.name
        self._warned = False

    def describe(self) -> str:
        return self.primary.describe()  # type: ignore[attr-defined]

    def prepare(self, text: str) -> Clip:
        try:
            return self.primary.prepare(text)
        except Exception as e:  # network, quota, bad key: keep talking with the local voice
            if not self._warned:
                self._warned = True
                tail = ", using the system voice instead" if self.fallback else ""
                self.on_error(f"{type(e).__name__}: {e}{tail}")
            if self.fallback:
                return self.fallback.prepare(text)
            raise


def create_engine(cfg: Config, on_error: Callable[[str], None] = print) -> Engine:
    vendor, arg = split_spec(cfg.tts)
    voice = arg or cfg.voice
    if vendor in {"off", "none", "text", "print"}:
        return NoVoice()
    if vendor in {"screen", "caption", "captions", "subtitles"}:
        return ScreenText(name=cfg.name) if sys.platform == "darwin" else TerminalText()
    if vendor == "system":
        return SystemVoice(voice, cfg.rate)
    if vendor in {"openai", "elevenlabs", "sarvam"}:
        primary: Engine
        if vendor == "sarvam":  # its speaker only from --tts sarvam:<speaker>: --voice may name a Mac voice
            primary = SarvamVoice(arg, cfg.api_key(vendor), cfg.reply_language)
        else:
            primary = (OpenAIVoice if vendor == "openai" else ElevenLabsVoice)(voice, cfg.api_key(vendor))
        try:
            fallback: Engine | None = SystemVoice("", cfg.rate)
        except TTSUnavailable:
            fallback = None
        return FallbackVoice(primary, fallback, on_error)  # type: ignore[return-value]
    raise TTSUnavailable(f"unknown voice engine {vendor!r} (screen, system, openai, elevenlabs, sarvam or off)")


# ---- the speaker ---------------------------------------------------------


class Speaker:
    def __init__(self, engine: Engine, on_error: Callable[[str], None] = print) -> None:
        self.engine = engine
        self.on_error = on_error
        self._text_q: queue.Queue[tuple[int, str]] = queue.Queue()
        self._clip_q: queue.Queue[tuple[int, Clip]] = queue.Queue()
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._gen = 0
        self._pending = 0
        self._current: Clip | None = None
        self.muted = False  # this request is answered on screen only: what is said now makes no sound
        self.last_spoke = 0.0  # time.monotonic() when the last sentence finished
        threading.Thread(target=self._prepare_loop, name="skipper-tts-prepare", daemon=True).start()
        threading.Thread(target=self._play_loop, name="skipper-tts-play", daemon=True).start()

    @property
    def busy(self) -> bool:
        return self._pending > 0

    def say(self, text: str) -> None:
        text = text.strip()
        if not text or self.muted:
            return
        with self._lock:
            self._pending += 1
            gen = self._gen
        self._text_q.put((gen, text))

    def stop(self) -> None:
        """Silence now and drop everything queued."""
        with self._lock:
            self._gen += 1
            current = self._current
        if current:
            current.stop()

    def wait(self, timeout: float | None = None) -> bool:
        """Block until everything queued has been spoken (or dropped)."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._idle:
            while self._pending:
                left = None if deadline is None else deadline - time.monotonic()
                if left is not None and left <= 0:
                    return False
                self._idle.wait(0.1 if left is None else min(0.1, left))
        return True

    def _finished_one(self) -> None:
        with self._idle:
            self._pending -= 1
            if self._pending == 0:
                self.last_spoke = time.monotonic()
                self._idle.notify_all()

    def _prepare_loop(self) -> None:
        while True:
            gen, text = self._text_q.get()
            clip: Clip | None = None
            if gen == self._gen:
                try:
                    clip = self.engine.prepare(text)
                except Exception as e:
                    self.on_error(f"voice failed: {type(e).__name__}: {e}")
            if clip is None or gen != self._gen:
                if clip:
                    clip.discard()
                self._finished_one()
                continue
            self._clip_q.put((gen, clip))

    def _play_loop(self) -> None:
        while True:
            gen, clip = self._clip_q.get()
            with self._lock:
                live = gen == self._gen
                if live:
                    self._current = clip
            if live:
                try:
                    clip.play()
                except Exception as e:
                    self.on_error(f"playback failed: {type(e).__name__}: {e}")
            clip.discard()
            with self._lock:
                self._current = None
            self._finished_one()
