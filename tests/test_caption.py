"""His replies as text on screen: the bubble's timing, drawing and plumbing."""

import json
import sys

import pytest

from skipper.config import Config
from skipper.screen import caption
from skipper.screen.caption import CaptionState, Captions, reading_secs, render, wrap
from skipper.speech import tts
from skipper.speech.tts import CaptionClip, ScreenText, Speaker, create_engine


def test_sentences_of_one_reply_stack_up_then_go():
    s = CaptionState()
    assert s.add("Paris, Boss.", now=0.0)
    assert s.add("Opening Safari for you.", now=0.5)
    assert s.text == "Paris, Boss. Opening Safari for you."
    assert s.visible(4.0)
    assert not s.visible(0.0 + reading_secs("Paris, Boss.") + reading_secs("Opening Safari for you.") + 0.01)


def test_a_new_reply_after_the_bubble_went_starts_fresh():
    s = CaptionState()
    s.add("First.", now=0.0)
    s.add("Second reply.", now=60.0)
    assert s.text == "Second reply." and s.visible(61.0)


def test_blank_text_is_ignored_and_clear_hides_at_once():
    s = CaptionState()
    assert not s.add("   ", now=0.0) and not s.visible(0.0)
    s.add("Hello.", now=0.0)
    s.clear()
    assert not s.visible(0.1)


def test_reading_time_grows_with_words_within_limits():
    assert reading_secs("Hi.") == 3.0
    assert reading_secs("word " * 200) == 12.0
    assert 3.0 < reading_secs("one two three four five six seven eight nine ten") < 12.0
    s = CaptionState()
    for _ in range(30):
        s.add("word " * 30, now=0.0)
    assert s.hide_at <= 20.0  # never stays up more than 20 s past the last sentence


def test_wrap_breaks_on_words():
    assert wrap("aa bb cc dd", lambda line: len(line) <= 5) == ["aa bb", "cc dd"]
    assert wrap("supercalifragilistic x", lambda line: len(line) <= 5) == ["supercalifragilistic", "x"]
    assert wrap("", lambda line: True) == []


def test_render_keeps_the_bubble_narrow_and_the_last_lines():
    short, w1, h1 = render("Paris, Boss.")
    long_, w2, h2 = render("word " * 400)
    assert short.size == (w1 * 2, h1 * 2) and w1 < w2 <= caption.WIDTH_PT
    assert h2 < 220  # five lines at most, older ones scroll off


class FakeProc:
    def __init__(self, argv, **kw):
        self.argv, self.written, self.alive = argv, [], True
        self.stdin = self

    def write(self, data):
        if not self.alive:
            raise BrokenPipeError
        self.written.append(json.loads(data))

    def flush(self):
        pass

    def poll(self):
        return None if self.alive else 0

    def close(self):
        self.alive = False

    def wait(self, timeout=None):
        return 0


def test_captions_start_the_helper_once_and_restart_it_if_it_dies(monkeypatch):
    started = []

    def popen(argv, **kw):
        started.append(FakeProc(argv))
        return started[-1]

    monkeypatch.setattr(caption.subprocess, "Popen", popen)
    c = Captions("Skipper")
    c.clear()  # nothing running yet: nothing to clear, nothing started
    assert started == []
    c.show("Hello, Boss.")
    c.show("All set.")
    assert len(started) == 1
    assert started[0].argv[1:] == ["-m", "skipper.screen.caption", "Skipper"]
    assert started[0].written == [{"text": "Hello, Boss."}, {"text": "All set."}]
    started[0].alive = False
    c.show("Back again.")
    assert len(started) == 2 and started[1].written == [{"text": "Back again."}]
    c.close()
    assert not started[1].alive


def test_captions_give_up_quietly_when_the_helper_cannot_start(monkeypatch):
    def popen(argv, **kw):
        raise OSError("no python")

    monkeypatch.setattr(caption.subprocess, "Popen", popen)
    c = Captions()
    c.show("Hello.")
    c.show("Still fine.")  # no exception, no retry storm
    assert c._broken


class ShownTo:
    def __init__(self):
        self.lines = []

    def show(self, text):
        self.lines.append(text)


def test_the_screen_engine_shows_each_sentence_without_holding_the_speaker():
    shown = ShownTo()
    speaker = Speaker(ScreenText(shown))
    speaker.say("The capital of France is Paris, Boss.")
    speaker.say("Opening Safari for you.")
    assert speaker.wait(timeout=2)  # nothing to wait for: the bubble keeps the text up
    assert shown.lines == ["The capital of France is Paris, Boss.", "Opening Safari for you."]
    assert isinstance(ScreenText(shown).prepare("x"), CaptionClip)


def test_screen_is_the_default_and_starts_nothing_until_she_replies(monkeypatch):
    monkeypatch.setattr(caption.subprocess, "Popen", lambda *a, **k: pytest.fail("started too early"))
    assert Config().tts == "screen"
    engine = create_engine(Config())
    assert "no audio" in engine.describe()
    if sys.platform == "darwin":
        assert isinstance(engine, ScreenText)


def test_other_systems_get_text_in_the_terminal(monkeypatch):
    monkeypatch.setattr(tts.sys, "platform", "linux")
    engine = create_engine(Config(tts="screen"))
    assert isinstance(engine, tts.TerminalText) and "terminal" in engine.describe()


class FakePanel:
    """Records what the helper shows; each pump moves a fake clock forward."""

    screen_w, screen_h = 1440, 900

    def __init__(self):
        self.now, self.shown, self.hidden = 0.0, [], 0

    def clock(self):
        return self.now

    def show(self, png, left, top, w, h):
        assert png[:4] == b"\x89PNG" and 0 <= left and top + h <= self.screen_h
        self.shown.append((self.now, w, h))

    def hide(self):
        self.hidden += 1

    def pump(self, seconds):
        self.now += seconds
        assert self.now < 120, "the helper never finished"


def test_the_helper_keeps_the_last_caption_up_after_skipper_exits():
    import os

    from skipper.screen.caption import serve

    read_end, write_end = os.pipe()
    os.write(write_end, b'{"text": "It\'s 12:06 PM, Boss."}\nnot json\n{"text": "Anything else?"}\n')
    os.close(write_end)  # a one-off `skipper chat "..."` exits right after replying
    panel = FakePanel()
    serve(panel, read_end, "Skipper", clock=panel.clock)
    os.close(read_end)
    assert len(panel.shown) == 1 and panel.shown[0][0] < 0.1  # both sentences, in one bubble, at once
    assert panel.hidden == 1
    up = reading_secs("It's 12:06 PM, Boss.") + reading_secs("Anything else?")
    assert up - 0.1 <= panel.now <= up + 0.2  # stayed up long enough to read, then went


def test_the_helper_hides_at_once_on_clear():
    import os

    from skipper.screen.caption import serve

    read_end, write_end = os.pipe()
    os.write(write_end, b'{"text": "Working on it."}\n{"clear": true}\n')
    os.close(write_end)
    panel = FakePanel()
    serve(panel, read_end, clock=panel.clock)
    os.close(read_end)
    assert panel.shown == [] and panel.now < 0.2
