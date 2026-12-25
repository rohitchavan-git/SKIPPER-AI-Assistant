"""F5: his own sentences in the language you asked in, all of them: not the brain's English rewording of
your request, no English left inside his questions, Roman Marathi read as Marathi, web addresses ignored."""

import io

import pytest

from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.languages import guess_language, in_language, phrase
from skipper.memory import Memory
from skipper.screen.agent import build_system
from skipper.screen.safety import SENDS, field_risk, said_secret, text_risk


@pytest.mark.parametrize("text,lang", [
    ("aai la message pathav", "mr"),  # Roman Marathi was read as English
    ("Notes ughad ani navin note kar", "mr"),
    ("Tumhi kay karta aahe?", "mr"),
    ("bijli ka bill bhar do", "hinglish"),  # was English
    ("amazon.in से लाल मग खरीद लो", "hi"),  # the web address made it Hinglish
    ("https://flipkart.com पर फ़ोन देखो", "hi"),
    ("मला amazon.in वर ऑर्डर करायचं आहे", "mr"),
    ("la la land is a movie", "en"),  # one Marathi-looking word, twice, isn't Marathi
    ("I sang in the hot lava pool today", "en"),
    ("Email the report to asha@example.com", "en"),
    ("mera WhatsApp kholo", "hinglish"),
])
def test_the_language_of_what_you_said(text, lang):
    assert guess_language(text) == lang


def test_no_english_left_in_his_questions():
    assert phrase("click_risk", "hi", what='"Send"', does=in_language(SENDS, "hi")) == \
        '"Send" पर क्लिक करूँ? (यह भेजा या पोस्ट हो जाएगा)'
    assert phrase("wont_type", "mr", why=in_language(text_risk("4111 1111 1111 1111"), "mr")).startswith(
        "हे मी टाइप करणार नाही (हा कार्ड नंबर वाटतो)")
    for why in [field_risk(secure=True), field_risk("Enter OTP"), field_risk("CVV"), field_risk("UPI PIN"),
                said_secret("typing the password"), text_risk("ABCDE1234F"), "delete it for good", "this step"]:
        for lang in ("hi", "mr", "hinglish"):
            assert in_language(why, lang) != why, (why, lang)
    assert in_language("send or post it", "en") == "send or post it"
    assert in_language("something new", "hi") == "something new"  # unknown: left as it is


class Brain:
    name = "chatgpt"

    def __init__(self, text):
        self.text = text

    def stream(self, system, messages):
        yield self.text


class Speaker:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def wait(self):
        pass


class Agent:
    def __init__(self):
        self.runs = []

    def run(self, task, look=False, language=""):
        self.runs.append((task, language))
        return "done"


def assistant(tmp_path, reply, **cfg):
    a = Assistant(Config(home=tmp_path, **cfg), Brain(reply), Speaker(), Memory(tmp_path),
                  Console("Skipper", stream=io.StringIO()))
    a._agent = Agent()
    return a


def test_the_screen_work_keeps_the_language_you_asked_in(tmp_path):
    a = assistant(tmp_path, "हो, करतो.\n>> screen in Notes, make a new list called Groceries")  # the brain's English
    a.handle("Notes मध्ये Groceries नावाची नवीन यादी बनव")
    assert a._agent.runs == [("in Notes, make a new list called Groceries", "mr")]
    a.handle("Notes mein Groceries naam ki nayi list bana do")
    assert a._agent.runs[-1][1] == "hinglish"
    a.handle("make a list called Groceries in Notes", language="hi")  # what speech-to-text heard wins
    assert a._agent.runs[-1][1] == "hi"


def test_a_task_from_claude_code_is_not_given_your_last_language(tmp_path):
    a = assistant(tmp_path, "ok")
    a.handle("नमस्ते")
    a.on_screen("open Notes", outside="Claude Code")
    assert a._agent.runs[-1] == ("open Notes", "")  # he guesses from the task itself


def test_the_agent_is_told_to_write_in_your_language(tmp_path):
    cfg = Config(home=tmp_path, reply_language="same")
    assert "Marathi (मराठी), not Hindi" in build_system(cfg, "live", lang="mr")
    assert "language the task is written in" in build_system(cfg, "live")  # nothing known: as before
    assert "Write say and question in Hindi." in build_system(Config(home=tmp_path, language="hi", reply_language="same"),
                                                              "live", lang="mr")  # Settings win
