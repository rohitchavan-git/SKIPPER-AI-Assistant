"""Settings > Wake word: type any name, and he listens for it from the next thing you say, however
speech-to-text spells it (in Latin letters or in Devanagari)."""

import pytest

from skipper.app.controller import Controller
from skipper.config import Config
from skipper.wake import DEFAULT_WAKE_WORD, clean_wake_word, find_wake, romanize, sound_key


@pytest.mark.parametrize("text,word,rest", [
    ("Jarvis, open Notes", "jarvis", "open Notes"),
    ("जार्विस, नोट्स खोलो", "jarvis", "नोट्स खोलो"),  # how Whisper writes it in a Hindi sentence
    ("Jarvis's turn now", "jarvis", "turn now"),
    ("Hey Alexa, what's the time", "alexa", "what's the time"),
    ("एलेक्सा नोट्स उघड", "alexa", "नोट्स उघड"),
    ("कंप्यूटर, नोट्स खोलो", "computer", "नोट्स खोलो"),
    ("open Notes, Jarvis", "jarvis", "open Notes"),
    ("Rohit, open Notes", "रोहित", "open Notes"),  # the word typed in Devanagari
    ("तारा, नोट्स खोलो", "tara", "नोट्स खोलो"),
    ("स्कीपर, नोट्स खोलो", "skipper", "नोट्स खोलो"),
])
def test_your_word_wakes_her_however_it_is_spelled(text, word, rest):
    assert find_wake(text, word) == (True, rest)


@pytest.mark.parametrize("text,word", [
    ("तेरा नाम क्या है", "tara"),  # "your": short words must sound exactly the same
    ("वह यहाँ रहता है", "rohit"),  # the same consonants, not the same word
    ("राहत मिली", "rohit"),
    ("Rohan, open Notes", "rohit"),
    ("Rohitash called", "rohit"),
    ("I'll serve it later", "jarvis"),
    ("मेरा कंपनी में काम है", "computer"),
    ("Maya said hi", "max"),
    ("the weather is nice", "alexa"),
])
def test_words_that_only_look_or_sound_a_bit_alike_do_not(text, word):
    assert find_wake(text, word)[0] is False


def test_devanagari_reads_as_it_sounds():
    assert romanize("रोहित") == "rohit" and romanize("जार्विस") == "jaarvis" and romanize("फ़ोन") == "fon"
    assert sound_key("Rohith") == sound_key("रोहित") == "rohit"
    assert sound_key("कंप्यूटर") == "kampyutar"  # the "n" before "p" is an "m"


@pytest.mark.parametrize("typed,word", [
    ("  Jarvis! ", "jarvis"), ("Hey Jarvis", "jarvis"), ("Mr. Stark", "mr stark"), ("जार्विस", "जार्विस"),
    ("ROHIT", "rohit"), ("", ""),
])
def test_what_you_type_is_tidied(typed, word):
    assert clean_wake_word(typed) == (word, "")


@pytest.mark.parametrize("typed", ["stop", "haan", "bas", "ok", "hi", "a1", "one two three", "hello", "क्या"])
def test_words_that_would_wake_her_all_the_time_are_refused(typed):
    assert clean_wake_word(typed)[1]


class FakeEars:
    wake_word = "rohit"


class FakeWhisper:
    who = "Rohit"


def test_a_new_word_applies_at_once_and_is_saved(tmp_path):
    saved = []
    c = Controller(Config(home=tmp_path), _View(), make_assistant=_Quiet, log=lambda line: None)
    c._save = saved.append
    c._ears, c._stt = FakeEars(), FakeWhisper()
    c.update("wake_word", "jarvis")
    assert (c.cfg.wake_word, c._ears.wake_word, c._stt.who) == ("jarvis", "jarvis", "Jarvis")
    assert saved == [{"wake_word": "jarvis"}]  # SKIPPER_WAKE_WORD in ~/.skipper/.env


def test_the_settings_box_saves_your_word_and_refuses_a_bad_one(tmp_path, monkeypatch):
    from AppKit import NSApplication

    from skipper.app import ui

    NSApplication.sharedApplication()
    panel = ui.PanelUI.alloc().init()
    try:
        c = Controller(Config(home=tmp_path), _View(), make_assistant=_Quiet, log=lambda line: None)
        c._save = None
        panel.controller = c
        panel.settings_window = panel._build_settings()
        panel._sync_settings()
        assert panel.wake_box.stringValue() == DEFAULT_WAKE_WORD.title()
        alerts = []
        monkeypatch.setattr(panel, "_alert", lambda title, text: alerts.append(text))
        panel.wake_box.setStringValue_("Hey Jarvis!")
        panel.wakeWordChanged_(panel.wake_box)
        assert c.cfg.wake_word == "jarvis" and panel.wake_box.stringValue() == "Jarvis" and not alerts
        panel.wake_box.setStringValue_("stop")
        panel.wakeWordChanged_(panel.wake_box)
        assert c.cfg.wake_word == "jarvis" and panel.wake_box.stringValue() == "Jarvis" and alerts
        panel.wake_box.setStringValue_("")
        panel.wakeWordChanged_(panel.wake_box)
        assert c.cfg.wake_word == DEFAULT_WAKE_WORD  # empty: back to Rohit
    finally:
        panel.status_item.statusBar().removeStatusItem_(panel.status_item)


class _View:
    def __getattr__(self, name):
        return lambda *a, **k: None


class _Quiet:
    def __init__(self, cfg, out):
        self.speaker, self.history = None, []

    def handle(self, text, language=""):
        return True
