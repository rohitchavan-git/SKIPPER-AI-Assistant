"""Your voice to text (`--stt`).

  auto               the default: Whisper on this Mac (mlx) when it is installed, else OpenAI with a key,
                     else faster-whisper
  mlx[:<model>]      Whisper on the Mac's graphics chip (Apple silicon): no key, audio never leaves it,
                     any language (default large-v3-turbo, compressed, ~460 MB; also small, or a
                     Hugging Face repo). Tuned for Hindi and Marathi: see languages.py.
  openai:<model>     OpenAI transcription (default gpt-4o-mini-transcribe)
  groq:<model>       Groq Whisper, very fast (default whisper-large-v3-turbo)
  local:<size>       faster-whisper on this computer: no key, audio never leaves it
                     (tiny, base, small, medium, large-v3; pip install 'friday-assistant[local-stt]')
  fake:<text>        always returns <text> (tests)
"""

from __future__ import annotations

import os
import platform
import threading
from typing import Protocol

from ..config import KEY_ENV, Config, split_spec
from ..languages import HINGLISH, marathi_or_hindi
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


# ---- Hindi and Marathi: see languages.py for telling them apart ------------------

_NAME_IN_DEVANAGARI = {"friday": "फ्राइडे", "jarvis": "जार्विस"}
_APPS = "Notes, Safari, YouTube, WhatsApp, Chrome, Mail"


def whisper_prompt(language: str, name: str = "Friday") -> str:
    """A short example of what you might say, for Whisper to follow: her name the way you
    write it, app names in English letters, and a sentence in your language."""
    dev = _NAME_IN_DEVANAGARI.get(name.lower(), "")
    lead = f"{dev}, {name}." if dev else f"{name}."
    if language == "mr":
        return f"{lead} नमस्कार, आज काय करायचं आहे? {_APPS} उघड आणि नवीन नोंद कर."
    if language == "hi":  # English words in English letters, the way Hindi speakers mix them in
        return (f"{lead} नमस्ते, आज क्या करना है? {_APPS} खोलो, app open करो, new note बनाओ, Mom को message भेजो, "
                "weather बताओ, alarm लगाओ.")
    if language == HINGLISH:  # Hindi in Roman letters, as people text it
        return (f"{name}. Haan boss, aaj kya karna hai? {_APPS} kholo. Mom ko WhatsApp message bhejo, "
                "Notes mein naya note banao, weather batao, alarm laga do.")
    return f"{lead} {_APPS}."


def whisper_language(code: str) -> str:
    """The language token Whisper decodes with. Hinglish is decoded as English with a Roman
    Hindi example, which makes Whisper write Hindi words in Roman letters."""
    return "en" if code == HINGLISH else code


def pcm_to_float16k(pcm: bytes, rate: int):
    """16-bit microphone audio to the 16 kHz floats Whisper reads."""
    import numpy as np

    audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    if rate != 16000 and len(audio):
        idx = np.linspace(0, len(audio) - 1, int(len(audio) * 16000 / rate))
        audio = np.interp(idx, np.arange(len(audio)), audio).astype(np.float32)
    return audio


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
        segments, _ = self.model.transcribe(pcm_to_float16k(pcm, rate), language=self.language, beam_size=1,
                                            initial_prompt=self.hint)
        return " ".join(s.text.strip() for s in segments).strip()


def model_folder(repo: str) -> str:
    """The speech model's folder. Once it has been downloaded, from the cache on this Mac: nothing goes
    over the network and nothing is printed. Only the first time it downloads, showing its progress."""
    if os.path.isdir(repo):
        return repo
    from huggingface_hub import snapshot_download

    try:
        return snapshot_download(repo, local_files_only=True)
    except Exception:  # not downloaded yet
        return snapshot_download(repo)


MLX_MODELS = {
    "turbo": "mlx-community/whisper-large-v3-turbo-q4",
    "large": "mlx-community/whisper-large-v3-turbo",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
}


def mlx_available() -> bool:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return False
    import importlib.util

    return importlib.util.find_spec("mlx_whisper") is not None


# Measured on synthetic clips: white noise, a fan and typing, read with these prompts, scored -0.45 at
# best; real short words (हो, नको, yes, बस) scored -0.02 to -0.30.
PRIMED_MIN_CONFIDENCE = -0.38

# The short words her ears listen for while she works (speech/ears.py), to prime Whisper with.
EARS_PROMPTS = {
    "en": "Friday. Yes. No. Stop. Wait. Go ahead. Okay. Cancel.",
    "hi": "फ्राइडे। हाँ। नहीं। रुको। बस। ठीक है। मत करो। कर दो।",
    "mr": "फ्राइडे. हो. होय. नाही. नको. थांब. थांबा. ठीक आहे. कर.",
}


class MLXWhisper:  # pragma: no cover - needs Apple silicon and the model; see tests for the helpers
    """Whisper on the Mac's graphics chip. One pass of the heavy audio encoder serves both
    language detection and writing it out: about 2 s a command on an M1.

    After `transcribe`, `last_language` holds what you spoke (an ISO code such as mr or hi).
    """

    def __init__(self, model: str = "", language: str = "", name: str = "Friday") -> None:
        if not mlx_available():
            raise STTError("Whisper on the Mac needs an Apple silicon Mac and: "
                           "pip install 'friday-assistant[voice]'")
        self.repo = MLX_MODELS.get(model or "turbo", model)
        self.name = f"mlx:{model or 'turbo'}"
        self.language = language.split("-")[0].lower()
        self.who = name
        self.last_language = ""
        self._last_feats = None  # the last clip's audio features, for transcribe_for_ears
        self.last_confidence = 0.0  # Whisper's average log-probability for the last transcription
        self._model = None
        self.path = ""  # the model's folder on this Mac, once loaded
        self._lock = threading.Lock()

    def load(self) -> None:
        """Load the model now (it downloads once, ~460 MB, the first time)."""
        with self._lock:
            if self._model is None:
                import mlx.core as mx
                from mlx_whisper.load_models import load_model

                self.path = model_folder(self.repo)
                self._model = load_model(self.path, dtype=mx.float16)

    def _decode(self, feats, language: str):
        from mlx_whisper import decoding

        opts = decoding.DecodingOptions(language=whisper_language(language), temperature=0.0,
                                        without_timestamps=True, fp16=True, prompt=whisper_prompt(language, self.who))
        return decoding.decode(self._model, feats, opts)[0]

    can_narrow = True  # transcribe(..., among=("en", "hi", "mr")) picks the language only from those
    live_ok = True  # on the Mac itself and quick enough to read what you say while you say it (speech/live.py)

    def transcribe_for_ears(self, pcm: bytes, rate: int, among: tuple[str, ...]) -> list[tuple[str, str, float]]:
        """While she works: [(text, language, confidence)], the plain transcription first. Confidence is
        Whisper's average log-probability (0 is sure; noise read as "Okay." scores about -0.5). For a clip under 1.6 s
        (a "हो", "nako", "stop"), a second reading follows: decoded in each of your languages, primed
        with the short words her ears listen for, the most confident one. Whisper often misses such
        words otherwise (हो -> "Bye.", थांब -> "Time.")."""
        from mlx_whisper import decoding

        text = self.transcribe(pcm, rate, among=among)
        heard = [(text, self.last_language, self.last_confidence)] if text else []
        if not text or len(pcm) / 2 / rate > 1.6 or self._last_feats is None:
            return heard  # noise (no second reading of that), or long enough for the first to be right
        best = None
        with self._lock:
            for lang in among:
                prompt = EARS_PROMPTS.get(lang)
                if not prompt:
                    continue
                opts = decoding.DecodingOptions(language=lang, temperature=0.0, without_timestamps=True, fp16=True,
                                                prompt=prompt)
                r = decoding.decode(self._model, self._last_feats, opts)[0]
                said = r.text.strip()
                if (not said or r.avg_logprob < PRIMED_MIN_CONFIDENCE or r.no_speech_prob > 0.5
                        or r.compression_ratio > 2.0):  # unsure (noise), silence, or "नाही. नाही. नाही. ..."
                    continue
                if best is None or r.avg_logprob > best[2]:
                    best = (said, lang, r.avg_logprob)
        if best and best[0] != text:
            heard.append(best)
        return heard

    def transcribe(self, pcm: bytes, rate: int, among: tuple[str, ...] = ()) -> str:
        """`among`: for one-word answers ("हो", "रुको"), which Whisper often takes for Japanese or
        Indonesian, choose the language only from the ones you speak."""
        import mlx.core as mx
        from mlx_whisper import audio as wa
        from mlx_whisper import decoding

        self.load()
        audio = pcm_to_float16k(pcm, rate)
        if len(audio) > 29 * 16000:  # longer than one window: the library's own loop
            import mlx_whisper

            r = mlx_whisper.transcribe(audio, path_or_hf_repo=self.path or self.repo, language=whisper_language(self.language) or None,
                                       initial_prompt=whisper_prompt(self.language, self.who),
                                       condition_on_previous_text=False)
            self.last_language = self.language or str(r.get("language") or "")
            return str(r.get("text", "")).strip()
        with self._lock:
            mel = wa.log_mel_spectrogram(audio, n_mels=self._model.dims.n_mels)
            mel = wa.pad_or_trim(mel, wa.N_FRAMES, axis=-2).astype(mx.float16)
            feats = self._model.embed_audio(mel[None])  # the heavy part, once
            self._last_feats = feats
            language = self.language
            if not language:
                _, probs = decoding.detect_language(self._model, feats)
                choices = {k: v for k, v in probs[0].items() if k in among} or probs[0]
                language = max(choices, key=choices.get)
            result = self._decode(feats, language)
            if not self.language and language in {"hi", "mr", "ne"}:
                guess = marathi_or_hindi(result.text)
                if guess and guess != language:
                    language = guess
                    result = self._decode(feats, language)
        if result.no_speech_prob > 0.6 and result.avg_logprob < -1.0:
            return ""  # noise, not speech: Whisper would otherwise make something up
        self.last_language = language
        self.last_confidence = float(result.avg_logprob)
        return result.text.strip()


class FakeSTT:
    def __init__(self, text: str) -> None:
        self.text = text
        self.name = f"fake:{text}"

    def transcribe(self, pcm: bytes, rate: int) -> str:
        return self.text


def create_stt(cfg: Config) -> STT:
    vendor, model = split_spec(cfg.stt)
    hint = f"{cfg.name}."  # helps the recognizer spell the wake word
    # Only Whisper on the Mac can write Hinglish in Roman letters; the others hear it as Hindi.
    plain = "hi" if cfg.language.lower() == HINGLISH else cfg.language
    if vendor == "auto":
        if mlx_available():
            return MLXWhisper("", cfg.language, cfg.name)
        if cfg.api_key("openai"):
            return CloudSTT("openai", "", cfg.api_key("openai"), plain, hint)
        try:
            return LocalWhisper("small", plain, hint)
        except STTError:
            raise STTError("no speech-to-text yet: on an Apple silicon Mac run "
                           "pip install 'friday-assistant[voice]'; elsewhere set OPENAI_API_KEY") from None
    if vendor == "mlx":
        return MLXWhisper(model, cfg.language, cfg.name)
    if vendor in CLOUD:
        return CloudSTT(vendor, model, cfg.api_key(vendor), plain, hint)
    if vendor in {"local", "whisper", "whisper-local"}:
        return LocalWhisper(model or "base", plain, hint)
    if vendor == "fake":
        return FakeSTT(model)
    raise STTError(f"unknown speech-to-text {vendor!r} (auto, mlx, openai, groq or local)")
