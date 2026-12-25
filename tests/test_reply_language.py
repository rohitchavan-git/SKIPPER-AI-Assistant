"""Settings > Reply language: he understands whatever you speak and answers in English unless you pick
another language (or "Same as you speak")."""

import io
import re

from skipper.app.controller import Controller
from skipper.app.settings import LANGUAGE, REPLY_LANGUAGE, SETTINGS
from skipper.assistant import Assistant
from skipper.cli import _config, build_parser
from skipper.config import Config
from skipper.console import Console
from skipper.languages import answer_language, phrase
from skipper.memory import Memory
from skipper.persona import build_system_prompt
from skipper.screen.agent import build_system

from test_agent import make  # the screen agent's test helpers


def test_english_unless_you_change_it(tmp_path):
    assert Config(home=tmp_path).reply_language == "en"
    assert answer_language("en", "mr", "Notes उघड") == "en"
    assert answer_language("mr", "hi", "Notes खोलो") == "mr"  # a fixed language wins over what you spoke
    assert answer_language("same", "mr", "anything") == "mr"
    assert answer_language("same", "", "Notes उघड आणि नवीन नोंद कर") == "mr"
    assert answer_language("same", "") == ""  # nothing known: the model goes by your words
    assert answer_language("", "mr") == "en"


def test_the_brain_answers_in_english_whatever_you_speak(tmp_path):
    prompt = build_system_prompt(Config(home=tmp_path), [], now=0, heard="mr")
    assert "Always reply in English, whatever language the user speaks" in prompt
    assert "They just spoke Marathi" not in prompt
    marathi = build_system_prompt(Config(home=tmp_path, reply_language="mr"), [], now=0, heard="hi")
    assert "Always reply in Marathi (मराठी), not Hindi, whatever language" in marathi
    same = build_system_prompt(Config(home=tmp_path, reply_language="same"), [], now=0, heard="mr")
    assert "They just spoke Marathi: reply in Marathi" in same


def test_the_screen_agent_answers_in_english_too(tmp_path):
    assert "Write say and question in English." in build_system(Config(home=tmp_path), "live", lang="mr")
    agent, _, said, _, asked, _ = make(tmp_path, [], consent=False, answers=[False])
    agent.run("मला आजची कामं दाखव", language="mr")
    assert agent.lang == "en" and asked[0] == phrase("consent", "en", who="ChatGPT (OpenAI), through your ChatGPT plan")
    assert said == [phrase("no_look", "en")]


class Speaker:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def wait(self):
        pass


def test_his_own_sentences_follow_the_setting(tmp_path):
    a = Assistant(Config(home=tmp_path, dry_run=True), None, Speaker(), Memory(tmp_path),
                  Console("Skipper", stream=io.StringIO()))
    a._agent = type("Agent", (), {"run": lambda self, task, look=False, language="": "done"})()
    a.handle("Notes उघडा", language="mr")
    assert a.speaker.said == [phrase("opening", "en", app="Notes")]
    a.cfg.reply_language = "mr"
    a.handle("Notes खोलो", language="hi")
    assert a.speaker.said[-1] == phrase("opening", "mr", app="Notes")
    assert all(re.search("[\u0900-\u097f]", a.greeting()) for _ in range(20))  # he greets you in Marathi too


class View:
    def __getattr__(self, name):
        return lambda *a, **k: None


class Quiet:
    def __init__(self, cfg, out):
        self.speaker, self.history, self.cfg = None, [], cfg

    def handle(self, text, language=""):
        return True


def test_the_setting_is_in_settings_and_is_saved(tmp_path):
    assert SETTINGS.index(REPLY_LANGUAGE) == SETTINGS.index(LANGUAGE) + 1
    assert REPLY_LANGUAGE.choices[:2] == (("English", "en"), ("Same as you speak", "same"))
    assert ("मराठी  Marathi", "mr") in REPLY_LANGUAGE.choices and REPLY_LANGUAGE.env == "SKIPPER_REPLY_LANGUAGE"
    saved = []
    cfg = Config(home=tmp_path)
    c = Controller(cfg, View(), make_assistant=Quiet, log=lambda line: None, save=saved.append)
    made = c.assistant()
    c.update("reply_language", "mr")
    assert saved == [{"reply_language": "mr"}] and cfg.reply_language == "mr"
    assert c.assistant() is made and made.cfg.reply_language == "mr"  # no rebuild: the next request uses it


def test_the_command_line_flag(tmp_path, monkeypatch):
    monkeypatch.setenv("SKIPPER_HOME", str(tmp_path))
    assert _config(build_parser().parse_args(["--reply-language", "same"])).reply_language == "same"
