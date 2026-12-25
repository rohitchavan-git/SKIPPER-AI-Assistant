import io

from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.memory import Memory
from skipper.persona import build_system_prompt
from skipper.providers import ProviderError
from skipper.providers.demo import DemoProvider


class RecordingSpeaker:
    def __init__(self):
        self.said = []
        self.stopped = 0

    def say(self, text):
        self.said.append(text)

    def stop(self):
        self.stopped += 1

    def wait(self, timeout=None):
        return True

    busy = False


class ScriptedProvider:
    name = "scripted"

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def stream(self, system, messages):
        self.calls.append((system, messages))
        for i in range(0, len(self.reply), 4):
            yield self.reply[i : i + 4]


class BrokenProvider:
    name = "broken"

    def stream(self, system, messages):
        raise ProviderError("No Claude credentials found.")
        yield  # pragma: no cover


def make(tmp_path, provider, **cfg):
    config = Config(home=tmp_path, dry_run=True, **cfg)
    speaker = RecordingSpeaker()
    out = io.StringIO()
    return Assistant(config, provider, speaker, Memory(tmp_path), Console("Skipper", stream=out)), speaker, out


def test_model_reply_is_spoken_sentence_by_sentence_and_commands_run(tmp_path):
    provider = ScriptedProvider("Of course, Boss. Pulling up the Stark Expo.\n>> search stark expo\nAnything else?")
    a, speaker, out = make(tmp_path, provider)
    assert a.handle("look up the stark expo for me and tell me about it")
    assert speaker.said == ["Of course, Boss.", "Pulling up the Stark Expo.", "Anything else?"]
    assert "dry run, would run: search stark expo" in out.getvalue()
    assert a.history[-1]["content"].endswith("Anything else?")


def test_instant_answer_skips_the_model(tmp_path):
    provider = ScriptedProvider("should not be called")
    a, speaker, _ = make(tmp_path, provider)
    assert a.handle("Rohit, open Spotify")
    assert provider.calls == []
    assert speaker.said[0] in {"Opening Spotify.", "Spotify, coming up.", "On it."}


def test_history_is_sent_back_to_the_model(tmp_path):
    provider = ScriptedProvider("Noted.")
    a, _, _ = make(tmp_path, provider)
    a.handle("my favourite colour is red, keep it in mind")
    a.handle("so what is my favourite colour then")
    _, messages = provider.calls[-1]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]


def test_provider_error_is_spoken_briefly(tmp_path):
    a, speaker, out = make(tmp_path, BrokenProvider())
    assert a.handle("tell me a story about the Mark 42 suit")
    assert speaker.said == ["Sorry Boss, I can't reach my brain right now."]
    assert "No Claude credentials found." in out.getvalue()


def test_goodbye_ends_the_session(tmp_path):
    a, speaker, _ = make(tmp_path, DemoProvider(delay=0))
    assert a.handle("goodbye") is False


def test_demo_provider_end_to_end(tmp_path):
    a, speaker, out = make(tmp_path, DemoProvider(delay=0))
    a.handle("play some music")
    assert speaker.said[0] == "Putting some music on."
    assert "youtube lofi hip hop radio" in out.getvalue()


def test_system_prompt(tmp_path):
    cfg = Config(home=tmp_path, language="hi", reply_language="same")
    prompt = build_system_prompt(cfg, ["Rohit likes chai"], now=0)
    assert "caption" in prompt and ">> open_app" in prompt  # on-screen text is the default
    assert "read aloud" in build_system_prompt(Config(home=tmp_path, tts="system"), [], now=0)
    assert "Reply in Hindi" in prompt and "- Rohit likes chai" in prompt
    assert ">> open_app" not in build_system_prompt(Config(home=tmp_path, actions=False), [], now=0)


class LookThenTask:
    """A screen agent whose look finds the answer needs a click first."""

    def __init__(self):
        self.runs = []

    def run(self, task, look=False, language=""):
        self.runs.append(look)
        return "needs hands" if look else "done"


def test_a_question_that_needs_a_click_becomes_a_task_at_your_level(tmp_path):
    a, *_ = make(tmp_path, ScriptedProvider(""), control="full")
    a.cfg.dry_run = False
    a._agent = LookThenTask()
    assert a.on_screen("what does the bank email say?", look=True) == "done"
    assert a._agent.runs == [True, False] and a.screen_mode == "full"


def test_in_guide_mode_a_question_that_needs_a_click_shows_the_steps(tmp_path):
    a, *_ = make(tmp_path, ScriptedProvider(""), control="guide")
    a._agent = LookThenTask()
    a.on_screen("what does the bank email say?", look=True)
    assert a._agent.runs == [True, False] and a.screen_mode == "guide"  # he shows you where to click
