"""The speech model belongs to the thread that loaded it (MLX: "There is no Stream(gpu, 1) in current thread").
SKIPPER loads it on one thread and hears you on others, so everything here asks from a new thread each time.

MLX is a stand-in that refuses the wrong thread the way the real one does, except in the last test."""

import sys
import threading
import types

import pytest

from skipper.speech import stt
from skipper.speech.one_thread import OneThread
from skipper.speech.stt import MLX_MODELS

pytest.importorskip("numpy")
RATE = 16000
SHORT, LONG = b"\x01\x00" * RATE, b"\x01\x00" * (RATE * 31)


def elsewhere(job, *args):
    """The job's answer from a new thread, or its error."""
    got = {}

    def run():
        try:
            got["answer"] = job(*args)
        except BaseException as e:
            got["error"] = e

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(20)
    assert not t.is_alive(), "it never answered"
    if "error" in got:
        raise got["error"]
    return got["answer"]


class Bound:
    """Something on the graphics chip: usable only from the thread that made it."""

    def __init__(self):
        self.home = threading.current_thread()

    def check(self):
        if threading.current_thread() is not self.home:
            raise RuntimeError("There is no Stream(gpu, 1) in current thread.")


class Mel(Bound):
    def astype(self, kind):
        self.check()
        return self

    def __getitem__(self, i):
        self.check()
        return self


class Model(Bound):
    dims = types.SimpleNamespace(n_mels=128)

    def __init__(self, path):
        super().__init__()
        self.path = path

    def embed_audio(self, mel):
        self.check()
        mel.check()
        return Mel()


@pytest.fixture
def mlx(monkeypatch):
    """A stand-in for mlx and mlx_whisper. `.cached` holds the models already on this Mac."""
    held = {}

    def decode(model, feats, opts):
        model.check()
        feats.check()
        return [types.SimpleNamespace(text=f" read with {model.path}", avg_logprob=-0.1, no_speech_prob=0.0,
                                      compression_ratio=1.0)]

    def detect(model, feats):
        model.check()
        return None, [{"en": 0.9, "ja": 0.1}]

    def transcribe(audio, path_or_hf_repo, **kw):  # the library keeps a model of its own
        held.setdefault("model", Model(path_or_hf_repo)).check()
        return {"text": " a long one", "language": "en"}

    def module(name, **parts):
        m = types.ModuleType(name)
        m.__dict__.update(parts)
        monkeypatch.setitem(sys.modules, name, m)
        return m

    core = module("mlx.core", float16="float16")
    module("mlx", core=core)
    audio = module("mlx_whisper.audio", N_FRAMES=3000, log_mel_spectrogram=lambda a, n_mels: Mel(),
                   pad_or_trim=lambda mel, n, axis: mel)
    decoding = module("mlx_whisper.decoding", decode=decode, detect_language=detect,
                      DecodingOptions=lambda **kw: kw)
    load = module("mlx_whisper.load_models", load_model=lambda path, dtype=None: Model(path))
    module("mlx_whisper", audio=audio, decoding=decoding, load_models=load, transcribe=transcribe)
    cached = {MLX_MODELS["turbo"]}
    monkeypatch.setattr(stt, "mlx_available", lambda: True)
    monkeypatch.setattr(stt, "is_cached", lambda repo: repo in cached)
    monkeypatch.setattr(stt, "model_folder", lambda repo, report=None: repo)
    monkeypatch.setattr(stt, "GPU", OneThread("test-whisper"))
    return types.SimpleNamespace(cached=cached)


def test_the_stand_in_refuses_another_thread_like_the_real_one():
    model = elsewhere(Model, "m")
    with pytest.raises(RuntimeError, match="no Stream"):
        model.embed_audio(Mel())


def test_loaded_on_one_thread_and_read_from_others(mlx):
    ears = stt.MLXWhisper("", "", "Rohit")
    elsewhere(ears.load)
    for _ in range(3):  # each request comes on a new thread
        assert elsewhere(ears.transcribe, SHORT, RATE) == f"read with {MLX_MODELS['turbo']}"
    assert ears.last_language == "en"
    assert ears.transcribe(SHORT, RATE).startswith("read with")


def test_long_recordings_and_the_short_words_he_listens_for_while_he_works(mlx):
    ears = stt.MLXWhisper("", "en", "Rohit")
    elsewhere(ears.load)
    assert elsewhere(ears.transcribe, LONG, RATE) == "a long one"
    assert elsewhere(ears.transcribe, LONG, RATE) == "a long one"
    assert elsewhere(ears.transcribe_for_ears, SHORT, RATE, ("en", "hi"))[0][1] == "en"


def test_a_new_model_from_the_settings_is_read_from_any_thread_too(mlx):
    for model in ("", "small"):
        ears = stt.MLXWhisper(model, "en", "Rohit")
        elsewhere(ears.load)
        assert elsewhere(ears.transcribe, LONG, RATE) == "a long one"  # the library's own model, kept between them
        assert elsewhere(ears.transcribe, SHORT, RATE) == f"read with {MLX_MODELS[model or 'turbo']}"


def test_the_better_model_that_arrives_later_can_be_read_with(mlx):
    mlx.cached.clear()
    ears = stt.MLXWhisper("", "en", "Rohit")
    better = threading.Event()
    ears.progress = lambda text: better.set() if "better ears are ready" in text else None
    elsewhere(ears.load)
    assert better.wait(10)
    assert elsewhere(ears.transcribe, SHORT, RATE) == f"read with {MLX_MODELS['turbo']}"


def test_the_one_thread_passes_errors_on_and_keeps_going():
    one = OneThread("test")
    with pytest.raises(ZeroDivisionError):
        one.run(lambda: 1 / 0)
    assert one.run(lambda: one.run(lambda: "asked from its own thread")) == "asked from its own thread"
    names = {elsewhere(one.run, lambda: threading.current_thread().name) for _ in range(3)}
    assert names == {"test"}


@pytest.mark.skipif(not stt.mlx_available(), reason="needs Apple silicon and mlx-whisper")
def test_the_real_model_reads_from_another_thread():
    """With the real MLX and whichever Whisper model is on this Mac: nothing is downloaded."""
    here = next((m for m in ("base", "small-q4", "turbo") if stt.is_cached(MLX_MODELS[m])), None)
    if here is None:
        pytest.skip("no speech model on this Mac yet")
    ears = stt.MLXWhisper(here, "en", "Rohit")
    elsewhere(ears.load)
    for clip in (SHORT, SHORT, LONG):
        assert isinstance(elsewhere(ears.transcribe, clip, RATE), str)
    assert isinstance(elsewhere(ears.transcribe_for_ears, SHORT, RATE, ("en", "hi")), list)
