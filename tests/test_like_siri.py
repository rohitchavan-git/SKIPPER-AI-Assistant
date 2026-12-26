"""Like Siri: the orb's movements (app/orb.py), answering aloud when you speak and on screen when you type
(Settings > Responses), the voices to pick from, and deleting the history."""

import math

import pytest
from test_app import FakeAssistant, FakeView
from test_assistant import RecordingSpeaker, ScriptedProvider

from skipper.app import orb as orbs
from skipper.app.controller import Controller, answers_aloud
from skipper.app.settings import HANDS_FREE, RESPONSES, SECTIONS, SETTINGS, SHORTCUT, VOICE, with_your_voices
from skipper.assistant import Assistant
from skipper.config import Config, panel_voice
from skipper.console import Console
from skipper.memory import Memory
from skipper.speech.tts import NoVoice, Speaker, voices_to_pick


def run(orb, seconds):
    for _ in range(round(seconds * 30)):
        orb.step(1 / 30)
    return orb


# ---- the orb --------------------------------------------------------------------------------


@pytest.mark.parametrize("state, talking, shows", [
    ("idle", False, orbs.RESTING), ("listening", False, orbs.LISTENING), ("thinking", False, orbs.THINKING),
    ("acting", False, orbs.WORKING), ("asking", False, orbs.WAITING), ("idle", True, orbs.SPEAKING),
    ("thinking", True, orbs.SPEAKING), ("listening", True, orbs.LISTENING),  # you come first
])
def test_what_the_orb_shows(state, talking, shows):
    assert orbs.mode(state, talking) == shows


def test_the_wave_follows_your_voice():
    orb = orbs.Orb()
    orb.mode = orbs.LISTENING
    quiet = run(orb, 0.5).height
    orb.hear(0.9)
    loud = run(orb, 0.5).height
    orb.hear(0.0)
    assert loud > quiet * 3 and run(orb, 1.0).height == pytest.approx(quiet, abs=0.02)


def test_thinking_is_a_ring_and_rest_needs_no_drawing():
    orb = orbs.Orb()
    assert orb.settled and orb.frame().glow == 0
    orb.mode = orbs.THINKING
    f = run(orb, 1.0).frame()
    assert len(f.spots) == orbs.DOTS and not f.ribbons and not orb.settled
    orb.mode = orbs.RESTING
    assert run(orb, 2.0).settled and orb.frame().ribbons and not orb.frame().spots


@pytest.mark.parametrize("mode", [orbs.LISTENING, orbs.SPEAKING, orbs.THINKING, orbs.WORKING, orbs.WAITING, orbs.RESTING])
def test_the_colour_stays_inside_the_glass(mode):
    orb = orbs.Orb()
    orb.mode = mode
    orb.hear(1.0)
    for _ in range(60):
        orb.step(1 / 30)
        f = orb.frame()
        assert all(math.hypot(x, y) < 1.02 for r in f.ribbons for x, y in r.points)
        assert all(math.hypot(s.x, s.y) + s.r < 1 for s in f.spots)


def test_with_reduce_motion_it_goes_straight_there():
    orb = orbs.Orb()
    orb.mode = orbs.THINKING
    orb.snap()
    assert orb.thinking == 1.0 and orb.t == 0.0


# ---- aloud or on screen ------------------------------------------------------------------------


@pytest.mark.parametrize("how, said, text, aloud", [
    ("automatic", True, "what's the time", True), ("automatic", False, "what's the time", False),
    ("automatic", False, "read it out loud", True), ("automatic", False, "read the rest", True),
    ("spoken", False, "what's the time", True), ("silent", True, "read it out loud", False),
])
def test_responses(how, said, text, aloud):
    assert answers_aloud(Config(responses=how), text, said) is aloud


def test_the_panels_voice():
    assert Config().responses == "automatic" and panel_voice(Config()) == "system"  # the default speaks when you do
    assert panel_voice(Config(tts="sarvam:ritu")) == "sarvam:ritu"
    assert panel_voice(Config(tts="off")) == "off" == panel_voice(Config(tts="system", responses="silent"))


def test_typed_is_silent_and_spoken_is_aloud(tmp_path):
    made = []

    class Told(FakeAssistant):
        def aloud(self, on):
            made.append(on)

    c = Controller(Config(home=tmp_path), FakeView(), make_assistant=lambda cfg, console: Told(cfg, console))
    c.submit("hello")
    c.wait(3)
    assert made == [False, True]  # and what comes later by itself, a timer, makes a sound again
    made.clear()
    c._called_with("hello", "en")
    c.wait(3)
    assert made == [True, True]


def test_a_silent_answer_is_shown_and_the_brain_knows_it_isnt_read_out(tmp_path):
    provider = ScriptedProvider("It is noon.")
    a = Assistant(Config(home=tmp_path, dry_run=True), provider, RecordingSpeaker(), Memory(tmp_path), Console())
    a.panel = True
    a.aloud(False)
    a.handle("tell me about noon")
    a.aloud(True)
    a.handle("tell me about one")
    silent, spoken = (call[0] for call in provider.calls)
    assert "read aloud" not in silent and "read aloud" in spoken


def test_a_muted_speaker_says_nothing_and_isnt_busy():
    s = Speaker(NoVoice())
    s.muted = True
    s.say("hello")
    assert not s.busy


# ---- settings ------------------------------------------------------------------------------------


def test_siris_settings_come_first():
    first = SECTIONS[0][1]
    assert first[0] is HANDS_FREE and first[1] is SHORTCUT and VOICE in first and RESPONSES in first
    assert len({s.field for s in SETTINGS}) == len(SETTINGS)


def test_the_voices_on_this_mac_without_the_joke_ones():
    voices = [("Samantha", "en_US"), ("Bad News", "en_US"), ("Rishi", "en_IN"), ("Lekha", "hi_IN"), ("Anna", "de_DE"),
              ("Moira (English (Ireland))", "en_IE"), ("Rishi", "en_IN")]
    picks = voices_to_pick(voices)
    assert picks[0] == ("Rishi (English, India)", "system:Rishi")
    assert {v for _, v in picks} == {"system:Rishi", "system:Samantha", "system:Lekha", "system:Moira"}
    shown = with_your_voices(VOICE, voices).choices
    assert shown[0][1] == "system" and shown[-1][1] == "sarvam" and with_your_voices(RESPONSES, voices) is RESPONSES


def test_delete_history(tmp_path):
    c = Controller(Config(home=tmp_path), FakeView(), make_assistant=lambda cfg, console: FakeAssistant(cfg, console))
    c.assistant().history = [{"role": "user", "content": "hi"}]
    for name in ("journal.jsonl", "journal.jsonl.bak", "app.log", "memory.json"):
        (tmp_path / name).write_text("x\n")
    with (tmp_path / "app.log").open("a") as log:  # as the running app has it
        assert c.delete_history()
        log.write("next\n")
    assert (tmp_path / "app.log").read_text() == "next\n" and c.assistant().history == []
    assert not (tmp_path / "journal.jsonl").exists() and not (tmp_path / "journal.jsonl.bak").exists()
    assert (tmp_path / "memory.json").exists()  # what he remembers has its own button
