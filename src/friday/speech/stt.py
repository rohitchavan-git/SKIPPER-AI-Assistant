"""Your voice to text (`--stt`).

  openai:<model>     OpenAI transcription (default gpt-4o-mini-transcribe)
  groq:<model>       Groq Whisper, very fast (default whisper-large-v3-turbo)
  local:<size>       faster-whisper on this computer: no key, audio never leaves it
                     (tiny, base, small, medium, large-v3; pip install 'friday-assistant[local-stt]')
  fake:<text>        always returns <text> (tests)
"""

from __future__ import annotations

from typing import Protocol

from ..config import KEY_ENV, Config, split_spec
from .audio import pcm_to_wav

CLOUD = {
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini-transcribe"),
    "groq": ("https://api.groq.com/openai/v1", "whisper-large-v3-turbo"),
}


class STTError(RuntimeError):
    pass


class STT(Protocol):
    name: str

    def transcribe(self, pcm: bytes, rate: int) -> str: ...


class CloudSTT:
    def __init__(self, vendor: str, model: str, api_key: str | None, language: str = "", hint: str = "") -> None:
        if not api_key:
            raise STTError(f"speech-to-text {vendor} needs {KEY_ENV[vendor]} (or use --stt local:base)")
        import httpx

        self.base, default = CLOUD[vendor]
        self.model = model or default
        self.name = f"{vendor}:{self.model}"
        self.key = api_key
        self.language = language.split("-")[0]
        self.hint = hint
        self.http = httpx.Client(timeout=httpx.Timeout(30.0, connect=5.0))

    def transcribe(self, pcm: bytes, rate: int) -> str:
        data = {"model": self.model, "response_format": "json"}
        if self.language:
            data["language"] = self.language
        if self.hint:
            data["prompt"] = self.hint
        files = {"file": ("speech.wav", pcm_to_wav(pcm, rate), "audio/wav")}
        try:
            r = self.http.post(f"{self.base}/audio/transcriptions", data=data, files=files,
                               headers={"Authorization": f"Bearer {self.key}"})
        except Exception as e:
            raise STTError(f"{self.name}: {type(e).__name__}") from e
        if r.status_code != 200:
            raise STTError(f"{self.name}: HTTP {r.status_code}")
        return str(r.json().get("text", "")).strip()


class LocalWhisper:
    def __init__(self, size: str = "base", language: str = "", hint: str = "") -> None:
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise STTError("local speech-to-text needs: pip install 'friday-assistant[local-stt]'") from e
        self.size = size or "base"
        self.name = f"local:{self.size}"
        self.language = language.split("-")[0] or None
        self.hint = hint or None
        self.model = WhisperModel(self.size, device="auto", compute_type="int8")

    def transcribe(self, pcm: bytes, rate: int) -> str:
        import numpy as np

        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if rate != 16000:  # faster-whisper expects 16 kHz
            idx = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / rate))
            audio = np.interp(idx, np.arange(len(audio)), audio).astype(np.float32)
        segments, _ = self.model.transcribe(audio, language=self.language, beam_size=1, initial_prompt=self.hint)
        return " ".join(s.text.strip() for s in segments).strip()


class FakeSTT:
    def __init__(self, text: str) -> None:
        self.text = text
        self.name = f"fake:{text}"

    def transcribe(self, pcm: bytes, rate: int) -> str:
        return self.text


def create_stt(cfg: Config) -> STT:
    vendor, model = split_spec(cfg.stt)
    hint = f"{cfg.name}."  # helps the recognizer spell the wake word
    if vendor in CLOUD:
        return CloudSTT(vendor, model, cfg.api_key(vendor), cfg.language, hint)
    if vendor in {"local", "whisper", "whisper-local"}:
        return LocalWhisper(model or "base", cfg.language, hint)
    if vendor == "fake":
        return FakeSTT(model)
    raise STTError(f"unknown speech-to-text {vendor!r} (openai, groq or local)")
