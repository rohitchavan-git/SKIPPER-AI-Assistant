"""When he can't hear you, he says why: macOS's switch, a microphone without sound, or a very quiet one."""

import types

import pytest
from test_app import FakeAssistant, FakeMic, FakeView

from skipper.app.controller import Controller
from skipper.config import Config
from skipper.speech import mic as mic_module
from skipper.speech.mic import Microphone
from skipper.speech.vad import EnergyVAD


def panel(tmp_path, make_mic, monkeypatch):
    monkeypatch.setattr("skipper.app.controller.LISTEN_FOR_S", 0.05)
    monkeypatch.setattr(mic_module, "input_device_name", lambda device=None: "AirPods")
    view = FakeView()
    c = Controller(Config(home=tmp_path), view, make_assistant=lambda cfg, out: FakeAssistant(cfg, out),
                   make_stt=lambda cfg: object(), make_mic=make_mic, log=lambda line: None)
    return c, view


@pytest.mark.parametrize("allowed, words", [(False, "turn SKIPPER on"), (None, "Click Allow")])
def test_macos_says_no(tmp_path, monkeypatch, allowed, words):
    opened = []
    c, view = panel(tmp_path, lambda level: pytest.fail("the microphone isn't opened"), monkeypatch)
    c.mic_access, c.on_mic_blocked = lambda: allowed, lambda: opened.append(1)
    c.listen()
    c.wait(3)
    assert any(words in text for kind, text in view.calls if kind == "note")
    assert opened == ([1] if allowed is False else [])  # its page opens when the switch is off


@pytest.mark.parametrize("peak, words", [(-120.0, "No sound at all came from AirPods"), (-55.0, "very quiet from AirPods"),
                                         (-20.0, "I didn't hear anything.")])
def test_what_the_microphone_gave(tmp_path, monkeypatch, peak, words):
    def make(level):
        m = FakeMic(level)
        m.peak_db = peak
        m.vad.threshold = EnergyVAD().threshold
        return m

    c, view = panel(tmp_path, make, monkeypatch)
    c.listen()
    c.wait(3)
    assert any(words in text for kind, text in view.calls if kind == "note")


def test_earphones_connected_since_he_started_are_found(monkeypatch):
    did = []

    class Stream:
        def __init__(self, **kw):
            did.append("open")

        start = stop = close = lambda self: None

    sd = types.SimpleNamespace(RawInputStream=Stream, _terminate=lambda: did.append("list again"),
                               _initialize=lambda: None)
    monkeypatch.setitem(__import__("sys").modules, "sounddevice", sd)
    monkeypatch.setattr(mic_module, "_open_now", [0])
    first, second = Microphone(), Microphone()
    first.start()
    second.start()  # the first is still open: reading the list again would cut it off
    assert did == ["list again", "open", "open"]
    first.stop()
    first.stop()  # twice does no harm
    second.stop()
    assert mic_module._open_now == [0]


def test_a_quiet_voice_across_a_quiet_room():
    import math
    import struct

    def tone(ms, db):
        amp = 32768 * 10 ** (db / 20) * math.sqrt(2)
        return struct.pack(f"<{ms * 16}h", *[int(amp * math.sin(i / 5)) for i in range(ms * 16)])

    vad, kinds = EnergyVAD(), []
    pcm = tone(900, -74) + tone(900, -53) + tone(900, -74)
    for i in range(0, len(pcm), 960):
        kinds += [kind for kind, _ in vad.push(pcm[i:i + 960])]
    assert kinds == ["start", "end"]


def test_buttons_work_on_the_first_click():
    pytest.importorskip("AppKit")
    from skipper.app import ui

    b = ui.FirstClickButton.buttonWithTitle_target_action_("Yes", None, None)
    assert b.acceptsFirstMouse_(None)
