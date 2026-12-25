"""His ears the first time: a small model within a minute, the best one in the background, with progress
in the panel. Nothing here downloads: Hugging Face and the models are stand-ins."""

import importlib.util
import time

import pytest

from skipper.app.controller import Controller
from skipper.config import Config
from skipper.speech import stt
from skipper.speech.stt import MLX_MODELS, DownloadNote, starter_repo

TURBO, SMALL, BASE = MLX_MODELS["turbo"], MLX_MODELS["small-q4"], MLX_MODELS["base"]
needs_mlx = pytest.mark.skipif(not stt.mlx_available(), reason="needs Apple silicon and mlx-whisper")


def test_english_starts_with_the_smallest_model_and_indian_languages_with_the_small_one():
    assert starter_repo("en") == BASE and starter_repo("en-IN") == BASE
    assert starter_repo("mr") == SMALL and starter_repo("hi") == SMALL and starter_repo("") == SMALL
    assert stt.MODEL_MB == {TURBO: 464, BASE: 81, SMALL: 197}


def test_the_download_line_says_how_much_how_fast_and_how_long():
    said, clock = [], [0.0]
    note = DownloadNote(said.append, "Getting his ears", clock=lambda: clock[0])
    note(0, 0)  # the size isn't known yet
    clock[0] = 1.0
    note(500_000, 197_000_000)  # too early to guess the time left
    assert said == ["Getting his ears: 0 of 197 MB"]
    clock[0] = 10.0
    note(30_000_000, 197_000_000)
    assert said[-1] == "Getting his ears: 30 of 197 MB, 3.0 MB/s, about 56 s left"
    clock[0] = 10.5
    note(31_000_000, 197_000_000)  # half a second later: not again yet
    assert len(said) == 2
    clock[0] = 100.0
    note(150_000_000, 464_000_000)
    assert said[-1] == "Getting his ears: 150 of 464 MB, 1.5 MB/s, about 3 min left"
    clock[0] = 100.1
    note(464_000_000, 464_000_000)  # the end always shows
    assert said[-1] == "Getting his ears: 464 of 464 MB"


@pytest.mark.skipif(importlib.util.find_spec("tqdm") is None, reason="needs tqdm")
def test_the_progress_bar_reports_bytes_instead_of_printing():
    seen = []
    Bar = stt.progress_bar(lambda done, total: seen.append((done, total)))
    bar = Bar(total=100, unit="B", desc="Downloading bytes")
    bar.update(40)
    other = Bar(total=100, unit="B", desc="Reconstructing (incomplete total...)", disable=True)
    other.update(70)  # the same bytes counted again on disk: not reported
    bar.close()
    other.close()
    assert seen == [(40, 100)]


@pytest.mark.skipif(importlib.util.find_spec("huggingface_hub") is None, reason="needs huggingface_hub")
def test_a_download_checks_for_room_first_and_waits_long_enough(monkeypatch):
    import huggingface_hub

    calls = []

    def snapshot(repo, local_files_only=False, **kw):
        if local_files_only:
            raise FileNotFoundError(repo)  # not on this Mac yet
        calls.append((repo, kw))
        return f"/cache/{repo}"

    monkeypatch.setattr(huggingface_hub, "snapshot_download", snapshot)
    monkeypatch.setattr(stt, "free_space_mb", lambda folder: 300)
    with pytest.raises(stt.STTError, match="about 464 MB, and this Mac has 300 MB free"):
        stt.model_folder(TURBO)
    assert calls == []
    monkeypatch.setattr(stt, "free_space_mb", lambda folder: 50_000)
    assert stt.model_folder(TURBO, report=lambda done, total: None) == f"/cache/{TURBO}"
    assert calls[0][1]["etag_timeout"] == 60 and calls[0][1]["tqdm_class"] is not None


@pytest.fixture
def models(monkeypatch):
    """Stand-ins for the Hugging Face cache and for loading a model."""
    import mlx_whisper.load_models as lm

    cached, fetched = set(), []

    def folder(repo, report=None):
        fetched.append(repo)
        if report:
            report(stt.MODEL_MB[repo] * 1_000_000, stt.MODEL_MB[repo] * 1_000_000)
        cached.add(repo)
        return f"/models/{repo}"

    monkeypatch.setattr(stt, "is_cached", lambda repo: repo in cached)
    monkeypatch.setattr(stt, "model_folder", folder)
    monkeypatch.setattr(lm, "load_model", lambda path, dtype=None: f"model at {path}")
    return cached, fetched


def until(check, seconds=5.0):
    end = time.monotonic() + seconds
    while not check() and time.monotonic() < end:
        time.sleep(0.01)
    return check()


@needs_mlx
def test_the_first_time_she_listens_with_a_small_model_then_switches_to_the_best(models):
    cached, fetched = models
    ears = stt.MLXWhisper("", "mr", "Rohit")
    said = []
    ears.progress = said.append
    ears.load()
    assert ears.loaded == SMALL and ears._model == f"model at /models/{SMALL}"  # voice works now
    assert said[0].startswith("Getting his ears: 197 of 197 MB")
    assert "His ears are ready" in said[1]
    assert until(lambda: ears.loaded == TURBO)  # the best one, downloaded in the background
    assert fetched == [SMALL, TURBO] and ears.path == f"/models/{TURBO}"
    assert until(lambda: any("better ears are ready" in s for s in said))
    assert any(s.startswith("Getting his better ears, in the background") for s in said)


@needs_mlx
def test_once_the_best_model_is_here_she_just_uses_it(models):
    cached, fetched = models
    cached.add(TURBO)
    ears = stt.MLXWhisper("", "en", "Rohit")
    said = []
    ears.progress = said.append
    ears.load()
    assert ears.loaded == TURBO and said == []  # nothing to download, nothing to say
    time.sleep(0.05)
    assert fetched == [TURBO]


@needs_mlx
def test_a_model_you_chose_is_used_as_it_is(models):
    cached, fetched = models
    ears = stt.MLXWhisper("small-q4", "hi", "Rohit")
    ears.load()
    time.sleep(0.05)
    assert ears.loaded == SMALL and fetched == [SMALL]  # no switching to another


class View:
    def __init__(self):
        self.notes, self.lines = [], []

    def set_state(self, s): pass
    def you(self, t): pass
    def her(self, t): pass
    def note(self, t): self.notes.append(t)
    def level(self, v): pass
    def ask(self, q): pass
    def release_focus(self): pass
    def progress(self, t): self.lines.append(t)


class Ears:
    progress = None

    def transcribe(self, pcm, rate):
        return ""


def test_the_panel_shows_the_download_in_one_line_and_a_note_when_done(tmp_path):
    view, log = View(), []
    c = Controller(Config(home=tmp_path), view, make_stt=lambda cfg: Ears(), log=log.append)
    ears = c.stt()
    ears.progress("Getting his ears: 30 of 197 MB")
    ears.progress("Getting his ears: 90 of 197 MB")
    assert view.lines == ["Getting his ears: 30 of 197 MB", "Getting his ears: 90 of 197 MB"] and view.notes == []
    ears.progress("His ears are ready: press the microphone and talk.")
    assert view.lines[-1] == "" and view.notes == ["His ears are ready: press the microphone and talk."]
    assert log == ["speech model: His ears are ready: press the microphone and talk."]
