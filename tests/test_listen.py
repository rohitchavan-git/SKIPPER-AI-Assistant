"""The hands-free loop with a fake microphone: each 'utterance' is its own transcript."""

import io
import threading

from friday.assistant import Assistant
from friday.config import Config
from friday.console import Console
from friday.listen import run_listen
from friday.memory import Memory
from friday.providers.demo import DemoProvider


class FakeMic:
    rate = 16000

    def __init__(self, phrases):
        self.queue = [p.encode() for p in phrases]
        self.muted = threading.Event()

    def start(self):
        pass

    def stop(self):
        pass

    def mute(self):
        self.muted.set()

    def unmute(self):
        self.muted.clear()

    def get(self, timeout=None):
        if not self.queue:
            raise KeyboardInterrupt  # ends the session like Ctrl+C
        return self.queue.pop(0)


class EchoSTT:
    name = "echo"

    def transcribe(self, pcm, rate):
        return pcm.decode()


class Speaker:
    busy = False
    last_spoke = 0.0

    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def stop(self):
        pass

    def wait(self, timeout=None):
        return True


def session(tmp_path, phrases, **cfg):
    config = Config(home=tmp_path, dry_run=True, **cfg)
    speaker, out = Speaker(), io.StringIO()
    console = Console("Friday", stream=out)
    a = Assistant(config, DemoProvider(delay=0), speaker, Memory(tmp_path), console)
    code = run_listen(a, speaker, EchoSTT(), config, console, mic=FakeMic(phrases))
    return code, speaker.said[1:], out.getvalue()  # [0] is the greeting


def test_wake_word_and_follow_up(tmp_path):
    code, said, log = session(tmp_path, ["let's order pizza", "Friday", "what's the date"], follow_up_s=8)
    assert code == 0
    assert "(heard, not for me: let's order pizza)" in log
    assert said[0] in {"Yes, Boss?", "I'm listening.", "Boss?"}
    assert said[1].startswith("It's ")  # answered without the wake word, inside the follow-up window


def test_without_follow_up_the_wake_word_is_needed(tmp_path):
    code, said, log = session(tmp_path, ["Friday open Spotify", "nice weather today"], follow_up_s=0)
    assert "dry run, would run: open_app Spotify" in log
    assert "(heard, not for me: nice weather today)" in log
    assert len(said) == 1


def test_goodbye_ends_listening(tmp_path):
    code, said, _ = session(tmp_path, ["Friday, goodbye", "Friday what time is it"])
    assert code == 0 and len(said) == 1  # the second request is never heard
