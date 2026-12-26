"""A patient voice (#14): he waits through your pauses, and reads out only the start of a long reply."""

from __future__ import annotations

import threading
import time

import pytest
from test_app import FakeView
from test_assistant import RecordingSpeaker, ScriptedProvider
from test_listen import FakeMic as ScriptMic
from test_listen import session
from test_live import FRAME, RATE, tone

from skipper import instant
from skipper.app.controller import Controller
from skipper.app.settings import SETTINGS
from skipper.assistant import Assistant
from skipper.config import Config
from skipper.memory import Memory
from skipper.persona import SHOWN
from skipper.speech import patience
from skipper.speech.live import LiveTranscriber
from skipper.speech.mic import Microphone, Utterance
from skipper.speech.patience import hear_out, join, unfinished
from skipper.speech.vad import EnergyVAD

# ---- what sounds unfinished ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    "open Notes and", "Open Notes and.", "Remind me to", "Send it to Rahul because…", "Open Notes,", "write um...",
    "Notes kholo aur", "Rahul ko", "नोट्स खोलो और", "नोट्स खोलो और।", "राहुल को", "नोट्स उघड आणि", "नोट्स उघड आणि.",
])
def test_unfinished(text):
    assert unfinished(text)


@pytest.mark.parametrize("text", [
    "", "open Notes", "Open Notes.", "turn it on", "log in", "do that", "call me", "open MATLAB", "who is this from?",
    "Notes kholo", "नोट्स खोलो", "नोट्स खोलो।", "नोट्स उघड", "play Band of Brothers", "set a timer for 5",
])
def test_finished(text):
    assert not unfinished(text)


def test_join():
    assert join("Open Notes and.", "write milk") == "Open Notes and write milk"
    assert join("Open Safari.", "Search for flights.") == "Open Safari. Search for flights."
    assert join("", "hello") == "hello" and join("hello", "") == "hello"


# ---- hearing you out ----------------------------------------------------------------------------------------------


class Pieces:
    """A microphone with pieces still to come. `talking`: how many of them you are already saying."""

    def __init__(self, *pieces, talking=0):
        self.pieces, self.already = list(pieces), talking
        self.asked = 0

    @property
    def talking(self):
        return self.already > 0

    def get(self, timeout=None):
        self.asked += 1
        if not self.pieces:
            time.sleep(min(timeout or 0, 0.01))
            return None
        self.already -= 1
        return self.pieces.pop(0).encode()


def read(pcm):
    return pcm.decode(), "en"


def test_a_finished_sentence_is_answered_at_once():
    mic = Pieces("never read")
    assert hear_out(mic, read, b"open Notes") == ("open Notes", "en")
    assert mic.asked == 0


def test_he_waits_for_the_rest():
    so_far = []
    mic = Pieces("write milk")
    assert hear_out(mic, read, b"Open Notes and.", on_piece=so_far.append)[0] == "Open Notes and write milk"
    assert so_far == ["Open Notes and."]


def test_if_you_say_no_more_he_takes_what_he_has():
    started = time.monotonic()
    assert hear_out(Pieces(), read, b"open Notes and", hold_s=0.1)[0] == "open Notes and"
    assert 0.1 <= time.monotonic() - started < 1


def test_already_talking_again_he_listens_on():
    mic = Pieces("Search for flights.", talking=1)
    assert hear_out(mic, read, b"Open Safari.")[0] == "Open Safari. Search for flights."


def test_talk_that_isnt_for_him_isnt_waited_for():
    mic = Pieces("more television", talking=1)
    assert hear_out(mic, read, b"and then he said and", request=lambda text: None)[0] == "and then he said and"
    assert mic.asked == 0


def test_a_comma_after_a_request_with_his_name_still_counts():
    from skipper.wake import find_wake

    mic = Pieces("write milk")
    text, _ = hear_out(mic, read, b"Rohit, open Notes,", request=lambda said: find_wake(said, "rohit")[1])
    assert text == "Rohit, open Notes write milk"


def test_a_noisy_room_cant_keep_him_for_ever():
    mic = Pieces(*["and"] * 50, talking=50)
    hear_out(mic, read, b"and")
    assert mic.asked == patience.MAX_PIECES - 1


def test_a_later_piece_that_cant_be_read_is_an_error_not_half_a_request():
    def broken(pcm):
        if pcm == b"wait, don't":
            raise RuntimeError("no network")
        return read(pcm)

    with pytest.raises(RuntimeError):
        hear_out(Pieces("wait, don't"), broken, b"delete it and")


# ---- the real microphone's pieces ---------------------------------------------------------------------------------


def test_the_microphone_knows_youre_talking_again(monkeypatch):
    mic = Microphone.__new__(Microphone)  # without a sound card
    import queue

    mic.vad, mic.utterances, mic._frames = EnergyVAD(rate=RATE), queue.Queue(), queue.Queue()
    mic.muted, mic._reset, mic._running = threading.Event(), threading.Event(), threading.Event()
    mic.on_level = mic.boost_db = mic.on_speech_start = mic.on_so_far = None
    mic._running.set()
    loop = threading.Thread(target=mic._loop, daemon=True)
    loop.start()

    def play(*parts):
        for ms in parts:
            pcm = tone(abs(ms), loud=ms > 0)
            for i in range(0, len(pcm), FRAME * 2):
                mic._frames.put(pcm[i:i + FRAME * 2])

    play(-600, 900, -900, 600)
    first = mic.get(timeout=2)
    assert isinstance(first, Utterance) and 800 <= first.spoken_ms <= 1000  # its own speech, not the next one's
    deadline = time.monotonic() + 2
    while not mic._frames.empty() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert mic.talking
    play(-900)
    assert mic.get(timeout=2) is not None
    assert not mic.talking
    mic._running.clear()
    loop.join(1)


def test_what_you_say_while_he_reads_isnt_taken_for_the_first_piece():
    class STT:
        last_language = "en"

        def transcribe(self, pcm, rate):
            live.offer(b"\x00\x00" * RATE * 5, 5000, True)  # you've gone on talking
            return f"{len(pcm) // 2 // rate} s"

    live = LiveTranscriber(STT(), RATE)
    assert live.final(b"\x00\x00" * RATE, 1000)[0] == "1 s"
    time.sleep(0.05)
    assert live.readings == 1
    live.close()


# ---- the panel ----------------------------------------------------------------------------------------------------


class PanelMic(Pieces):
    rate = RATE

    def __init__(self, *pieces, left=b"", **kw):
        super().__init__(*pieces, **kw)
        self.left, self.stopped = left, False
        self.vad = type("V", (), {"active": False, "spoken_ms": 0.0})()

    def start(self):
        pass

    def unmute(self):
        pass

    def stop(self):
        self.stopped = True

    def take(self):
        left, self.left = self.left, b""
        return left


class TextSTT:
    last_language = "en"

    def __init__(self, on_read=None):
        self.on_read = on_read

    def transcribe(self, pcm, rate):
        if self.on_read:
            self.on_read()
        return pcm.decode()


class HearingView(FakeView):
    def hearing(self, text):
        self.calls.append(("hearing", text))


def said_to_panel(tmp_path, mic, stt=None, **cfg):
    handled, view = [], HearingView()

    class Asked:
        def handle(self, text, language="", opened=""):
            handled.append(text)

    c = Controller(Config(home=tmp_path, **cfg), view, make_assistant=lambda config, console: Asked(),
                   make_stt=lambda config: stt or TextSTT(), make_mic=lambda on_level: mic)
    if stt is not None:
        stt.panel = c
    assert c.listen()
    c.wait(5)
    assert mic.stopped
    return handled, view


def test_the_panel_waits_for_the_rest(tmp_path):
    handled, view = said_to_panel(tmp_path, PanelMic("Rohit, open Notes and.", "write milk"))
    assert handled == ["open Notes and write milk"]
    assert ("hearing", "open Notes and") in view.calls  # what he has so far stays in the bar
    assert view.states[:2] == ["listening", "thinking"]


def test_set_to_answer_right_away(tmp_path):
    mic = PanelMic("open Notes and", "write milk")
    assert said_to_panel(tmp_path, mic, pauses="answer")[0] == ["open Notes and"]


def test_clicking_the_waveform_ends_the_wait_and_keeps_your_words(tmp_path):
    stt = TextSTT()
    stt.on_read = lambda: stt.panel.stop_listening()
    handled, _ = said_to_panel(tmp_path, PanelMic("open Notes and", left=b"write milk"), stt)
    assert handled == ["open Notes and write milk"]


def test_stop_while_he_waits_drops_the_request(tmp_path):
    stt = TextSTT()
    stt.on_read = lambda: stt.panel.stop()
    assert said_to_panel(tmp_path, PanelMic("open Notes and", "write milk"), stt)[0] == []


# ---- hands-free ---------------------------------------------------------------------------------------------------


def test_hands_free_waits_too(tmp_path, monkeypatch):
    monkeypatch.setattr(ScriptMic, "talking", False, raising=False)
    result = session(tmp_path, ["Rohit, remember that I like tea and", "coffee"])
    assert "remember that I like tea and coffee" in "".join(map(str, result))


# ---- short spoken replies -----------------------------------------------------------------------------------------

LONG = ("The meeting moved to Thursday at four in the big room. Everyone has said yes except Meera. "
        "She is travelling until Wednesday night and may join by phone. The agenda has three items now. "
        "Budget comes first.")


def replying(tmp_path, reply, panel=True, **cfg):
    shown = []

    class Shown:
        def her(self, text):
            shown.append(text)

        def __getattr__(self, name):
            return lambda *a, **k: None

    provider = ScriptedProvider(reply)
    a = Assistant(Config(home=tmp_path, dry_run=True, **{"tts": "system", **cfg}), provider, RecordingSpeaker(),
                  Memory(tmp_path), Shown())
    a.panel = panel
    a.shown = shown
    return a, provider


def test_a_long_reply_is_shown_whole_and_only_begun_aloud(tmp_path):
    a, _ = replying(tmp_path, LONG)
    a.handle("what's new with the meeting")
    assert " ".join(a.shown) == LONG
    assert a.speaker.said == ["The meeting moved to Thursday at four in the big room.",
                              "Everyone has said yes except Meera.", "The rest is in the panel."]


def test_read_the_rest(tmp_path):
    a, provider = replying(tmp_path, LONG)
    a.handle("what's new with the meeting")
    a.speaker.said.clear()
    a.handle("Rohit, read the rest.")
    assert " ".join(a.speaker.said) == LONG.split("Meera. ")[1]
    assert len(provider.calls) == 1  # no brain needed
    a.handle("read the rest")  # nothing left: an ordinary request again
    assert len(provider.calls) == 2


def test_a_long_reply_with_a_next_step_keeps_both(tmp_path):
    """With help at the right moment (#16): the suggestion is never read out or left for "read the rest", and
    asking for the rest doesn't bring the old card back."""
    a, provider = replying(tmp_path, LONG + "\n>> suggest reminder | Remind me on Thursday at three")
    a.handle("what's new with the meeting")
    assert a.next_step == ("reminder", "Remind me on Thursday at three")
    assert a.speaker.said[-1] == "The rest is in the panel."
    assert not any("Remind me" in s for s in a.shown + a.speaker.said + a.unread)
    a.speaker.said.clear()
    a.handle("read the rest")
    assert " ".join(a.speaker.said) == LONG.split("Meera. ")[1]
    assert a.next_step is None and len(provider.calls) == 1


def test_a_question_at_the_end_is_always_read_out(tmp_path):
    a, _ = replying(tmp_path, LONG + " Shall I tell Meera?")
    a.handle("what's new with the meeting")
    assert a.speaker.said[-2:] == ["The rest is in the panel.", "Shall I tell Meera?"]


def test_tiny_sentences_dont_use_up_what_he_says(tmp_path):
    a, _ = replying(tmp_path, "Sure, Boss. Let me see. The answer is forty two.")
    a.handle("what is the answer")
    assert a.speaker.said[-1] == "The answer is forty two."


def test_one_short_sentence_more_is_just_said(tmp_path):
    a, _ = replying(tmp_path, LONG.split(" She is")[0] + " She is travelling.")
    a.handle("what's new with the meeting")
    assert a.speaker.said[-1] == "She is travelling."


@pytest.mark.parametrize("ask,options", [
    ("read the meeting notes out loud", {}),
    ("what's new", {"spoken_replies": "all"}),
    ("what's new", {"panel": False}),  # a terminal across the room: nothing to look at
])
def test_everything_is_read_out(tmp_path, ask, options):
    a, provider = replying(tmp_path, LONG, **options)
    a.handle(ask)
    assert " ".join(a.speaker.said) == LONG
    assert SHOWN not in provider.calls[0][0]


def test_replies_on_screen_are_unchanged(tmp_path):
    a, provider = replying(tmp_path, LONG, responses="silent")
    a.handle("what's new")
    assert " ".join(a.speaker.said) == LONG and SHOWN not in provider.calls[0][0]


def test_the_brain_is_told_to_put_the_answer_first(tmp_path):
    a, provider = replying(tmp_path, LONG)
    a.handle("what's new")
    assert SHOWN in provider.calls[0][0]


@pytest.mark.parametrize("text", ["read the rest", "Rohit, read me the rest please", "baaki sunao", "बाकी पढ़ो",
                                  "बाकी प\u095dो", "बाकी सुना दो", "बाकीचं वाच", "what's the rest"])
def test_asking_for_the_rest(text):
    assert instant.asks_rest(text)


def test_not_asking_for_the_rest():
    assert not instant.asks_rest("read the rest of my email from Meera")
    assert not instant.asks_aloud("open my reading list")
    assert instant.asks_aloud("ye email padhkar sunao") and instant.asks_aloud("हे वाचून दाखव")


def test_the_settings_are_there():
    fields = [s.field for s in SETTINGS]
    assert "pauses" in fields and "spoken_replies" in fields
