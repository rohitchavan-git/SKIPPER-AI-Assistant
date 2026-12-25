"""The panel (`skipper app`), without a screen: its logic, settings and shortcut."""

import os
import threading
import time

import pytest

from skipper.app.controller import Controller, PanelConsole
from skipper.app.settings import CONTROL, LANGUAGE, SETTINGS, SHORTCUT, carbon_hotkey, save, shortcut_label
from skipper.config import Config
from skipper.speech.mic import level
from skipper.speech.vad import EnergyVAD


class FakeView:
    def __init__(self):
        self.calls = []
        self.states = []
        self.asked = threading.Event()

    def set_state(self, state):
        self.states.append(state)

    def you(self, text):
        self.calls.append(("you", text))

    def her(self, sentence):
        self.calls.append(("her", sentence))

    def note(self, text):
        self.calls.append(("note", text))

    def progress(self, text):
        self.calls.append(("progress", text))

    def level(self, value):
        self.calls.append(("level", round(value, 2)))

    def ask(self, question):
        self.calls.append(("ask", question))
        self.asked.set()

    def release_focus(self):
        self.calls.append(("release", ""))

    def said(self):
        return [c[1] for c in self.calls if c[0] == "her"]


class FakeSpeaker:
    def __init__(self):
        self.stopped = 0

    def stop(self):
        self.stopped += 1


class FakeAssistant:
    """Says one sentence per word of the request; "screen" runs a fake screen task, "ask" asks."""

    def __init__(self, cfg, console, gate=None):
        self.cfg, self.out, self.gate = cfg, console, gate
        self.speaker = FakeSpeaker()
        self.history = []
        self.handled = []
        self._agent = None

    def handle(self, text, language="", opened=""):
        self.handled.append((text, language))
        if self.gate:
            self.gate.wait(2)
        if text == "screen":
            self.on_screen_change(True)
            self.out.act("click at 10,10")
            self.on_screen_change(False)
        if text == "ask":
            self.out.her("Send it?")
            self.out.her("Sent." if self.confirm("Send it?") else "Okay, I won't.")
            return True
        for word in text.split():
            self.out.her(word)
        self.history.append(text)
        return True


def controller(tmp_path, view=None, gate=None, **kw):
    view = view or FakeView()
    made = []

    def make(cfg, console):
        made.append(FakeAssistant(cfg, console, gate))
        return made[-1]

    c = Controller(Config(home=tmp_path), view, make_assistant=make, **kw)
    return c, view, made


def test_a_typed_request_is_answered_in_the_panel(tmp_path):
    c, view, made = controller(tmp_path)
    assert c.submit("  hello   there ")
    c.wait(2)
    assert view.calls[0] == ("you", "hello there")
    assert view.said() == ["hello", "there"]
    assert view.states == ["thinking", "idle"] and c.state == "idle"


def test_hinglish_typed_is_answered_in_hinglish(tmp_path):
    c, view, made = controller(tmp_path)
    c.submit("Rohit, mera WhatsApp kholo aur Mom ko message bhejo")
    c.wait(2)
    assert made[0].handled[0][1] == "hinglish"


def test_one_request_at_a_time(tmp_path):
    gate = threading.Event()
    c, view, made = controller(tmp_path, gate=gate)
    assert c.submit("first")
    assert not c.listen()
    assert c.submit("second")  # typed while he's busy: it comes next
    assert ("note", "Next, after this: second") in view.calls
    gate.set()
    c.wait(2)
    assert c.submit("third")
    c.wait(2)
    assert [h[0] for h in made[0].handled] == ["first", "second", "third"]


def test_stop_drops_the_rest_of_the_reply(tmp_path):
    gate = threading.Event()
    c, view, made = controller(tmp_path, gate=gate)
    c.submit("one two three")
    time.sleep(0.05)

    class Agent:
        stop = threading.Event()

    made[0]._agent = Agent()
    c.stop()
    gate.set()
    c.wait(2)
    assert view.said() == [] and ("note", "Stopped.") in view.calls
    assert made[0].speaker.stopped == 1 and Agent.stop.is_set()


def test_she_steps_out_of_the_way_before_using_your_apps(tmp_path):
    c, view, made = controller(tmp_path)
    c.submit("screen")
    c.wait(2)
    kinds = [k for k, _ in view.calls]
    assert kinds.index("release") < kinds.index("note")  # the keyboard is given back before he acts
    assert view.states[:3] == ["thinking", "acting", "thinking"]


@pytest.mark.parametrize("yes", [True, False])
def test_questions_are_answered_with_the_buttons(tmp_path, yes):
    c, view, made = controller(tmp_path)
    c.submit("ask")
    assert view.asked.wait(2)
    assert c.state == "asking"
    c.answer(yes)
    c.wait(2)
    assert view.said()[-1] == ("Sent." if yes else "Okay, I won't.")
    assert view.states[-2:] == ["thinking", "idle"]


def test_stop_while_asking_means_no(tmp_path):
    c, view, made = controller(tmp_path)
    c.submit("ask")
    assert view.asked.wait(2)
    c.stop()
    c.wait(2)
    assert "Sent." not in view.said()


# ---- talking -----------------------------------------------------------------------


class FakeVAD:
    active = False


class FakeMic:
    rate = 16000

    def __init__(self, on_level, utterance=None, partial=b""):
        self.on_level, self.utterance, self.partial = on_level, utterance, partial
        self.vad = FakeVAD()
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def unmute(self):
        pass

    def get(self, timeout=None):
        self.on_level(0.5)
        time.sleep(0.01)
        u, self.utterance = self.utterance, None
        return u

    def take(self):
        return self.partial


class FakeSTT:
    name = "fake"

    def __init__(self, text, language):
        self.text, self.last_language = text, language

    def transcribe(self, pcm, rate):
        return self.text


def test_the_microphone_hears_one_request(tmp_path):
    mics = []
    c, view, made = controller(
        tmp_path, make_mic=lambda on_level: mics.append(FakeMic(on_level, b"\x01\x00" * 800)) or mics[-1],
        make_stt=lambda cfg: FakeSTT("रोहित, नोट्स खोलो", "hi"))
    assert c.listen()
    c.wait(2)
    assert view.states[:2] == ["listening", "thinking"]
    assert ("level", 0.5) in view.calls and ("level", 0.0) in view.calls  # the waveform moves, then rests
    assert ("you", "नोट्स खोलो") in view.calls  # his name is taken off
    assert made[0].handled == [("नोट्स खोलो", "hi")]
    assert mics[0].stopped  # the microphone is closed again


def test_clicking_the_waveform_answers_what_you_said_so_far(tmp_path):
    c, view, made = controller(
        tmp_path, make_mic=lambda on_level: FakeMic(on_level, None, partial=b"\x01\x00" * 800),
        make_stt=lambda cfg: FakeSTT("open Notes", "en"))
    c.listen()
    time.sleep(0.05)
    c.stop_listening()
    c.wait(2)
    assert made[0].handled == [("open Notes", "en")]


def test_nothing_heard(tmp_path, monkeypatch):
    import skipper.app.controller as ctl

    monkeypatch.setattr(ctl, "LISTEN_FOR_S", 0.05)
    c, view, made = controller(tmp_path, make_mic=lambda on_level: FakeMic(on_level),
                               make_stt=lambda cfg: FakeSTT("", ""))
    c.listen()
    c.wait(2)
    assert ("note", "I didn't hear anything.") in view.calls and made == []


def test_mic_level_and_taking_a_half_finished_sentence():
    assert level(b"\x00\x00" * 480) == 0.0
    assert level(b"\xff\x7f" * 480) == 1.0
    vad = EnergyVAD(rate=16000)
    assert vad.take() == b""
    loud = (b"\x00\x40" * 480)
    for _ in range(10):
        vad.push(loud)
    assert vad.active and len(vad.take()) > 0 and not vad.active


# ---- settings -------------------------------------------------------------------------


def test_settings_changes_are_saved_and_used(tmp_path):
    saved = []
    c, view, made = controller(tmp_path, save=saved.append)
    c.submit("hi")
    c.wait(2)
    c.update("control", "live")
    assert saved == [{"control": "live"}] and c.cfg.control == "live"
    c.submit("again")
    c.wait(2)
    assert len(made) == 2 and made[1].history == ["hi", "again"]  # new hands, same conversation
    c.update("control", "live")
    assert len(saved) == 1  # no change, nothing saved


def test_changing_the_language_keeps_the_speech_model(tmp_path):
    class MLXWhisper:
        language = ""

    c, view, made = controller(tmp_path, make_stt=lambda cfg: MLXWhisper())
    stt = c.stt()
    c.update("language", "mr")
    assert c.stt() is stt and stt.language == "mr"


def test_saving_keeps_your_other_lines(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# mine\nOPENAI_API_KEY=sk-x\nSKIPPER_CONTROL=full\nSKIPPER_LANGUAGE=hi\n")
    monkeypatch.delenv("SKIPPER_CONTROL", raising=False)
    save(env, {"control": "live", "language": "", "shortcut": "ctrl+alt+space"})
    assert env.read_text() == "# mine\nOPENAI_API_KEY=sk-x\nSKIPPER_CONTROL=live\nSKIPPER_SHORTCUT=ctrl+alt+space\n"
    assert os.environ["SKIPPER_CONTROL"] == "live" and "SKIPPER_LANGUAGE" not in os.environ
    monkeypatch.delenv("SKIPPER_CONTROL")
    monkeypatch.delenv("SKIPPER_SHORTCUT")
    save(tmp_path / "new" / ".env", {"control": "full"})
    assert (tmp_path / "new" / ".env").read_text().endswith("SKIPPER_CONTROL=full\n")
    monkeypatch.delenv("SKIPPER_CONTROL")


def test_settings_offered_match_config(tmp_path):
    cfg = Config(home=tmp_path)
    for s in SETTINGS:
        assert hasattr(cfg, s.field), s.field
        assert len({v for _, v in s.choices}) == len(s.choices)
    assert CONTROL.label_for("full").startswith("Full access") and CONTROL.choices[0][1] == "full"
    assert LANGUAGE.label_for("mr") == "मराठी  Marathi" and LANGUAGE.label_for("") .startswith("Automatic")
    assert [label for label, _ in SHORTCUT.choices] == [shortcut_label(v) for _, v in SHORTCUT.choices]


def test_shortcuts():
    assert shortcut_label("ctrl+space") == "⌃Space" and shortcut_label("cmd+shift+space") == "⇧⌘Space"
    assert carbon_hotkey("ctrl+space") == (49, 4096)
    assert carbon_hotkey("cmd+shift+space") == (49, 256 + 512)
    with pytest.raises(ValueError):
        carbon_hotkey("space")  # a shortcut without a modifier would take the key from every app


def test_fastest_thinks_less(tmp_path):
    from skipper.providers import create_provider

    fast = create_provider(Config(home=tmp_path, speed="fastest"))
    assert fast.extra[-2:] == ["-c", "model_reasoning_effort=low"]
    assert create_provider(Config(home=tmp_path)).extra == []


def test_the_panel_console_logs_everything_and_shows_only_live_output():
    view, log = FakeView(), []
    live = [True]
    out = PanelConsole(view, lambda: live[0], log.append)
    out.her("Hi.")
    out.act("click at 1,2")
    live[0] = False
    out.her("Gone.")
    assert view.calls == [("her", "Hi."), ("note", "click at 1,2")]
    assert log == ["skipper: Hi.", "  ⚙ click at 1,2", "skipper: Gone."]
