"""Your voice to text (`--stt`).

  auto               the default: Whisper on this Mac (mlx) when it is installed, else OpenAI with a key,
                     else faster-whisper
  mlx[:<model>]      Whisper on the Mac's graphics chip (Apple silicon): no key, audio never leaves it,
                     any language (default large-v3-turbo, compressed, ~460 MB; also small, or a
                     Hugging Face repo). Tuned for Hindi and Marathi: see languages.py.
  openai:<model>     OpenAI transcription (default gpt-4o-mini-transcribe)
  groq:<model>       Groq Whisper, very fast (default whisper-large-v3-turbo)
  sarvam             Sarvam AI, made for Hindi, Marathi and other Indian languages, on your key (see sarvam.py)
  local:<size>       faster-whisper on this computer: no key, audio never leaves it
                     (tiny, base, small, medium, large-v3; pip install 'skipper-ai-assistant[local-stt]')
  fake:<text>        always returns <text> (tests)
"""

from __future__ import annotations

import os
import platform
import shutil
import threading
import time
from pathlib import Path
from typing import Callable, Protocol

from ..config import KEY_ENV, Config, split_spec
from ..languages import HINGLISH, marathi_or_hindi
from .audio import pcm_to_wav
from .one_thread import OneThread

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

_NAME_IN_DEVANAGARI = {"rohit": "रोहित", "skipper": "स्किपर", "jarvis": "जार्विस"}
_APPS = "Notes, Safari, YouTube, WhatsApp, Chrome, Mail"


def whisper_prompt(language: str, name: str = "Rohit") -> str:
    """A short example of what you might say, for Whisper to follow: the wake word (`name`) the way you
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


def spoken_wake_word(cfg: Config) -> str:
    """The wake word as you say it ("Rohit"): what Whisper is primed with, so it spells it right."""
    return (cfg.wake_word or cfg.name).strip().title()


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
            raise STTError("local speech-to-text needs: pip install 'skipper-ai-assistant[local-stt]'") from e
        self.size = size or "base"
        self.name = f"local:{self.size}"
        self.language = language.split("-")[0] or None
        self.hint = hint or None
        self.model = WhisperModel(self.size, device="auto", compute_type="int8")

    def transcribe(self, pcm: bytes, rate: int) -> str:
        segments, _ = self.model.transcribe(pcm_to_float16k(pcm, rate), language=self.language, beam_size=1,
                                            initial_prompt=self.hint)
        return " ".join(s.text.strip() for s in segments).strip()


def is_cached(repo: str) -> bool:
    """Is this speech model already on this Mac?"""
    if os.path.isdir(repo):
        return True
    try:
        from huggingface_hub import snapshot_download

        snapshot_download(repo, local_files_only=True)
        return True
    except Exception:
        return False


def progress_bar(report: Callable[[int, int], None]):
    """A progress bar class for Hugging Face downloads that hands bytes done and the total to `report`,
    instead of printing a bar."""
    import io

    from tqdm.auto import tqdm

    class Bar(tqdm):
        def __init__(self, *args, **kwargs):
            kwargs["disable"] = False  # counted even where bars are turned off
            kwargs["file"] = io.StringIO()
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            shown = super().update(n)
            if getattr(self, "unit", "") == "B" and str(self.desc).startswith("Downloading"):
                try:
                    report(int(self.n), int(self.total or 0))
                except Exception:
                    pass
            return shown

    return Bar


def model_folder(repo: str, report: Callable[[int, int], None] | None = None) -> str:
    """The speech model's folder. Once it has been downloaded, from the cache on this Mac: nothing goes
    over the network. The first time it downloads, telling `report` its progress, after checking there's
    room for it, with timeouts long enough for a slow connection; a broken download resumes next time."""
    if os.path.isdir(repo):
        return repo
    from huggingface_hub import snapshot_download

    try:
        return snapshot_download(repo, local_files_only=True)
    except Exception:  # not downloaded yet
        pass
    try:
        from huggingface_hub import constants
    except ImportError:
        constants = None
    cache = getattr(constants, "HF_HUB_CACHE", os.path.expanduser("~/.cache/huggingface/hub"))
    need_mb = MODEL_MB.get(repo, 500)
    free_mb = free_space_mb(cache)
    if free_mb is not None and free_mb < need_mb * 1.5:
        raise STTError(f"not enough free space for his ears: they need about {need_mb} MB, and this Mac has "
                       f"{free_mb} MB free")
    if constants is not None and getattr(constants, "HF_HUB_DOWNLOAD_TIMEOUT", 60) < 60:
        constants.HF_HUB_DOWNLOAD_TIMEOUT = 60  # the default 10 s gives up on a slow mobile connection
    return snapshot_download(repo, etag_timeout=60, tqdm_class=progress_bar(report) if report else None)


def free_space_mb(folder: str) -> int | None:
    path = Path(folder)
    while not path.exists() and path != path.parent:
        path = path.parent
    try:
        return int(shutil.disk_usage(path).free / 1e6)
    except OSError:
        return None


MLX_MODELS = {
    "turbo": "mlx-community/whisper-large-v3-turbo-q4",
    "large": "mlx-community/whisper-large-v3-turbo",
    "small": "mlx-community/whisper-small-mlx",
    "medium": "mlx-community/whisper-medium-mlx",
    "base": "mlx-community/whisper-base-mlx-q4",
    "small-q4": "mlx-community/whisper-small-mlx-q4",
}
# Download sizes, measured on Hugging Face (24 Dec 2026)
MODEL_MB = {MLX_MODELS["turbo"]: 464, MLX_MODELS["base"]: 81, MLX_MODELS["small-q4"]: 197}


def starter_repo(language: str) -> str:
    """The small model he listens with while the best one downloads. On a Hindi test clip the 81 MB one
    wrote Roman letters with mistakes and the 197 MB one wrote Devanagari almost right; both got English
    right. So English gets the smaller one, everyone else the other."""
    return MLX_MODELS["base"] if language.split("-")[0].lower() == "en" else MLX_MODELS["small-q4"]


class DownloadNote:
    """Turns download progress into a line for the panel, at most every `every` seconds:
    "Getting his ears: 42 of 197 MB, 3.1 MB/s, about 50 s left"."""

    def __init__(self, say: Callable[[str], None], what: str, every: float = 1.5,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.say, self.what, self.every, self.clock = say, what, every, clock
        self.start = clock()
        self.last = float("-inf")

    def __call__(self, done: int, total: int) -> None:
        now = self.clock()
        if total <= 0 or (now - self.last < self.every and done < total):
            return  # the size isn't known yet, or too soon to say it again
        self.last = now
        mb, of = done / 1e6, total / 1e6
        rate = mb / max(now - self.start, 0.001)
        text = f"{self.what}: {mb:.0f} of {of:.0f} MB"
        if now - self.start >= 2 and mb >= 1 and total > done:  # too early, and the guess is wild
            left = (of - mb) / rate
            text += f", {rate:.1f} MB/s, about {left:.0f} s left" if left < 90 else \
                f", {rate:.1f} MB/s, about {left / 60:.0f} min left"
        self.say(text)


def mlx_available() -> bool:
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return False
    import importlib.util

    return importlib.util.find_spec("mlx_whisper") is not None


# Measured on synthetic clips: white noise, a fan and typing, read with these prompts, scored -0.45 at
# best; real short words (हो, नको, yes, बस) scored -0.02 to -0.30.
PRIMED_MIN_CONFIDENCE = -0.38

# The short words his ears listen for while he works (speech/ears.py), to prime Whisper with.
EARS_PROMPTS = {
    "en": "Rohit. Yes. No. Stop. Wait. Go ahead. Okay. Cancel.",
    "hi": "रोहित। हाँ। नहीं। रुको। बस। ठीक है। मत करो। कर दो।",
    "mr": "रोहित. हो. होय. नाही. नको. थांब. थांबा. ठीक आहे. कर.",
}


GPU = OneThread("skipper-whisper")  # every MLX call goes through here, also after the settings change the model


class MLXWhisper:  # pragma: no cover - needs Apple silicon and the model; see tests for the helpers
    """Whisper on the Mac's graphics chip. One pass of the heavy audio encoder serves both
    language detection and writing it out: about 2 s a command on an M1.

    After `transcribe`, `last_language` holds what you spoke (an ISO code such as mr or hi).

    With no model chosen, the first time (before the 464 MB model is on this Mac) he starts with a small
    one (`starter_repo`), so voice works within a minute, and gets the best one in the background, which
    he switches to once it has loaded. Loading and reading happen on one thread (`GPU`), whichever thread
    asks: MLX refuses otherwise. `progress` (set by the panel) hears how the downloads go.
    """

    def __init__(self, model: str = "", language: str = "", name: str = "Rohit") -> None:  # name: the wake word
        if not mlx_available():
            raise STTError("Whisper on the Mac needs an Apple silicon Mac and: "
                           "pip install 'skipper-ai-assistant[voice]'")
        self.repo = MLX_MODELS.get(model or "turbo", model)
        self.name = f"mlx:{model or 'turbo'}"
        self.language = language.split("-")[0].lower()
        self.who = name
        self.last_language = ""
        self._last_feats = None  # the last clip's audio features, for transcribe_for_ears
        self.last_confidence = 0.0  # Whisper's average log-probability for the last transcription
        self._model = None
        self.path = ""  # the model's folder on this Mac, once loaded
        self.auto = not model  # no model chosen: a small one first, if the best one isn't here yet
        self.loaded = ""  # the model he listens with now
        self.progress: Callable[[str], None] | None = None
        self._lock = threading.Lock()

    def _say(self, text: str) -> None:
        if self.progress is not None:
            try:
                self.progress(text)
            except Exception:
                pass

    def load(self) -> None:
        """Load the model now. The first time it downloads: a small one first when none was chosen."""
        with self._lock:
            if self._model is None:
                repo = self.repo
                if self.auto and not is_cached(repo):
                    repo = starter_repo(self.language)
                fetch = None if is_cached(repo) else DownloadNote(self._say, "Getting his ears")
                self.path = model_folder(repo, fetch)
                self._model = GPU.run(self._read_model, self.path)
                self.loaded = repo
                if fetch is not None:
                    self._say("His ears are ready: press the microphone and talk.")
                if repo != self.repo:
                    threading.Thread(target=self._get_the_best, name="skipper-stt-best", daemon=True).start()

    @staticmethod
    def _read_model(path: str):
        """On the GPU thread: the model in that folder, in memory."""
        import mlx.core as mx
        from mlx_whisper.load_models import load_model

        return load_model(path, dtype=mx.float16)

    def _switch_to(self, path: str) -> None:
        """On the GPU thread, so never in the middle of reading something with the other model."""
        self._model, self.path, self.loaded = self._read_model(path), path, self.repo

    def _get_the_best(self) -> None:
        """In the background: download the best model, load it, and switch to it."""
        try:
            path = model_folder(self.repo, DownloadNote(self._say, "Getting his better ears, in the background"))
            GPU.run(self._switch_to, path)
            self._say("His better ears are ready: he understands Hindi and Marathi best now.")
        except Exception as e:  # he keeps the small one, and tries again next time he starts
            self._say(f"He couldn't get his better ears ({e}); he'll try again next time.")

    def _decode(self, feats, language: str):
        from mlx_whisper import decoding

        opts = decoding.DecodingOptions(language=whisper_language(language), temperature=0.0,
                                        without_timestamps=True, fp16=True, prompt=whisper_prompt(language, self.who))
        return decoding.decode(self._model, feats, opts)[0]

    can_narrow = True  # transcribe(..., among=("en", "hi", "mr")) picks the language only from those
    live_ok = True  # on the Mac itself and quick enough to read what you say while you say it (speech/live.py)

    def transcribe_for_ears(self, pcm: bytes, rate: int, among: tuple[str, ...]) -> list[tuple[str, str, float]]:
        """While he works: [(text, language, confidence)], the plain transcription first. Confidence is
        Whisper's average log-probability (0 is sure; noise read as "Okay." scores about -0.5). For a clip under 1.6 s
        (a "हो", "nako", "stop"), a second reading follows: decoded in each of your languages, primed
        with the short words his ears listen for, the most confident one. Whisper often misses such
        words otherwise (हो -> "Bye.", थांब -> "Time.")."""
        self.load()
        return GPU.run(self._read_for_ears, pcm, rate, among)

    def _read_for_ears(self, pcm: bytes, rate: int, among: tuple[str, ...]) -> list[tuple[str, str, float]]:
        from mlx_whisper import decoding

        text = self._read(pcm, rate, among)
        heard = [(text, self.last_language, self.last_confidence)] if text else []
        if not text or len(pcm) / 2 / rate > 1.6 or self._last_feats is None:
            return heard  # noise (no second reading of that), or long enough for the first to be right
        best = None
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
        self.load()  # here, not on the GPU thread: the first time, it downloads
        return GPU.run(self._read, pcm, rate, among)

    def _read(self, pcm: bytes, rate: int, among: tuple[str, ...]) -> str:
        import mlx.core as mx
        from mlx_whisper import audio as wa
        from mlx_whisper import decoding

        audio = pcm_to_float16k(pcm, rate)
        if len(audio) > 29 * 16000:  # longer than one window: the library's own loop
            import mlx_whisper

            r = mlx_whisper.transcribe(audio, path_or_hf_repo=self.path or self.repo, language=whisper_language(self.language) or None,
                                       initial_prompt=whisper_prompt(self.language, self.who),
                                       condition_on_previous_text=False)
            self.last_language = self.language or str(r.get("language") or "")
            return str(r.get("text", "")).strip()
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
    hint = f"{spoken_wake_word(cfg)}."  # helps the recognizer spell the wake word
    # Only Whisper on the Mac can write Hinglish in Roman letters; the others hear it as Hindi.
    plain = "hi" if cfg.language.lower() == HINGLISH else cfg.language
    if vendor == "auto":
        if mlx_available():
            return MLXWhisper("", cfg.language, spoken_wake_word(cfg))
        if cfg.api_key("openai"):
            return CloudSTT("openai", "", cfg.api_key("openai"), plain, hint)
        try:
            return LocalWhisper("small", plain, hint)
        except STTError:
            raise STTError("no speech-to-text yet: on an Apple silicon Mac run "
                           "pip install 'skipper-ai-assistant[voice]'; elsewhere set OPENAI_API_KEY") from None
    if vendor == "mlx":
        return MLXWhisper(model, cfg.language, spoken_wake_word(cfg))
    if vendor in CLOUD:
        return CloudSTT(vendor, model, cfg.api_key(vendor), plain, hint)
    if vendor == "sarvam":
        from .sarvam import SarvamSTT

        return SarvamSTT(model, cfg.api_key("sarvam"), cfg.language, spoken_wake_word(cfg))
    if vendor in {"local", "whisper", "whisper-local"}:
        return LocalWhisper(model or "base", plain, hint)
    if vendor == "fake":
        return FakeSTT(model)
    raise STTError(f"unknown speech-to-text {vendor!r} (auto, mlx, sarvam, openai, groq or local)")
