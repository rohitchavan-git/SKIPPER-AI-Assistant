"""Starting while you are still talking: pauses offer what you said so far, it is read early, the app you
name opens before you finish, and a request that starts by opening an app skips the routing call."""

import array
import io
import math
import threading
import time

import pytest
from test_app import FakeView
from test_assistant import RecordingSpeaker, ScriptedProvider

from skipper.app.controller import Controller
from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.memory import Memory
from skipper.opening import find_opening
from skipper.speech.live import LiveTranscriber
from skipper.speech.vad import EnergyVAD

RATE = 16000
FRAME = 480  # 30 ms


def tone(ms, loud=True):
    n = int(RATE * ms / 1000)
    amp = 8000 if loud else 0
    return array.array("h", (int(amp * math.sin(i / 5)) for i in range(n))).tobytes()


def feed(vad, *parts):
    """Push speech (positive ms) and silence (negative ms) in 30 ms frames; return the events."""
    events = []
    for ms in parts:
        pcm = tone(abs(ms), loud=ms > 0)
        for i in range(0, len(pcm), FRAME * 2):
            for kind, audio in vad.push(pcm[i:i + FRAME * 2]):
                events.append((kind, round(len(audio) / 2 / RATE, 2), vad.spoken_ms, vad.paused))
    return events


# ---- the voice detector's offers ---------------------------------------------------------------------------

def quiet_room():
    vad = EnergyVAD(offers=True)
    feed(vad, -600)  # it learns the room first
    return vad


def test_a_pause_offers_what_was_said_so_far():
    vad = quiet_room()
    events = feed(vad, 900, -400, 600, -900)
    kinds = [e[0] for e in events]
    assert kinds == ["start", "so_far", "so_far", "end"]  # at the pause in the middle, and after the last word
    middle, last = events[1], events[2]
    assert middle[3] and last[3]  # both at a pause
    assert 800 <= middle[2] <= 1000 and 1400 <= last[2] <= 1600  # how much speech each holds
    assert vad.spoken_ms == last[2]  # still known after the end, for the final reading


def test_long_talk_without_a_pause_is_offered_once_early():
    vad = quiet_room()
    events = feed(vad, 2500, -900)
    offers = [e for e in events if e[0] == "so_far"]
    assert len(offers) == 2
    assert not offers[0][3] and 1550 <= offers[0][2] <= 1700  # mid-word: not at a pause
    assert offers[1][3]  # the pause after the last word


def test_no_offers_unless_asked():
    vad = EnergyVAD()
    feed(vad, -600)
    assert [e[0] for e in feed(vad, 900, -400, 600, -900)] == ["start", "end"]


# ---- reading early ---------------------------------------------------------------------------------------

class SlowSTT:
    """Text grows with the audio; each reading takes a while, like Whisper."""

    live_ok = True

    def __init__(self, words, seconds=0.05, gate=None):
        self.words, self.seconds, self.gate = words, seconds, gate
        self.read = []
        self.last_language = "en"

    def transcribe(self, pcm, rate):
        if self.gate is not None:
            self.gate.wait(2)
        time.sleep(self.seconds)
        s = len(pcm) / 2 / rate
        self.read.append(round(s, 1))
        return " ".join(self.words[: max(1, int(s))])


def test_the_reading_at_the_last_pause_is_the_final_one():
    stt = SlowSTT("open Notes and start a note".split())
    partial = []
    live = LiveTranscriber(stt, RATE, lambda text, lang, paused: partial.append((text, paused)))
    live.offer(b"\x00\x00" * RATE * 2, 2000, True)
    assert live.final(b"\x00\x00" * RATE * 3, 2050) == ("open Notes", "en")  # 50 ms more speech: the same
    assert stt.read == [2.0] and partial == [("open Notes", True)]  # Whisper ran once, not twice
    live.close()


def test_more_speech_after_the_reading_is_read_again():
    stt = SlowSTT("open Notes and start a note".split())
    live = LiveTranscriber(stt, RATE)
    live.offer(b"\x00\x00" * RATE * 2, 2000, True)
    time.sleep(0.2)
    assert live.final(b"\x00\x00" * RATE * 4, 3500)[0] == "open Notes and start"
    assert stt.read == [2.0, 4.0]
    live.close()


def test_only_the_newest_offer_is_read():
    gate = threading.Event()
    stt = SlowSTT("a b c d e f".split(), gate=gate)
    live = LiveTranscriber(stt, RATE)
    live.offer(b"\x00\x00" * RATE * 1, 1000, False)
    time.sleep(0.05)  # that one is being read
    live.offer(b"\x00\x00" * RATE * 2, 2000, True)
    live.offer(b"\x00\x00" * RATE * 3, 3000, True)  # replaces the 2 s one, never read
    gate.set()
    assert live.final(b"\x00\x00" * RATE * 3, 3000)[0] == "a b c"
    assert stt.read == [1.0, 3.0]
    live.close()


def test_too_little_audio_isnt_read():
    stt = SlowSTT(["hi"])
    live = LiveTranscriber(stt, RATE)
    live.offer(b"\x00\x00" * int(RATE * 0.5), 500, True)
    time.sleep(0.1)
    assert stt.read == []
    live.close()


# ---- which app you asked for -------------------------------------------------------------------------------

APPS = {"notes": "Notes", "safari": "Safari", "googlechrome": "Google Chrome", "whatsapp": "WhatsApp",
        "calculator": "Calculator", "systemsettings": "System Settings"}


@pytest.mark.parametrize("text,complete,app,rest", [
    ("Rohit, open Notes, and start a new note called Groceries with Milk, Eggs and Bread.", True,
     "Notes", "start a new note called Groceries with Milk, Eggs and Bread"),
    ("Rohit, open Notes, and start.", False, "Notes", "start"),
    ("open Notes", True, "Notes", ""),
    ("Open the Notes app and type hello", True, "Notes", "type hello"),
    ("please open up Safari, then search for flights", True, "Safari", "search for flights"),
    ("Open Google Chrome and go to youtube", True, "Google Chrome", "go to youtube"),
    ("open chrome", True, "Google Chrome", ""),
    ("open settings and turn on dark mode", True, "System Settings", "turn on dark mode"),
    ("Rohit, Notes, खोलो, और grocery नाम का नया note बनाओ.", True, "Notes", "grocery नाम का नया note बनाओ"),
    ("नोट्स खोलो और नया नोट बनाओ", True, "Notes", "नया नोट बनाओ"),
    ("Rohit, Notes, खोलो,", False, "Notes", ""),  # the verb came after the name: it's whole
    ("Safari खोलो और गोवा की फ्लाइट्स ढूंढो।", True, "Safari", "गोवा की फ्लाइट्स ढूंढो"),
    ("WhatsApp kholo aur Mom ko message bhejo", True, "WhatsApp", "Mom ko message bhejo"),
    ("Calculator kholo.", True, "Calculator", ""),
    ("Rohit, Safari, खूलो.", True, "Safari", ""),  # how Whisper wrote "Safari kholo" said by an Indian voice
    ("Notes उघडा आणि नवीन नोट बनवा", True, "Notes", "नवीन नोट बनवा"),
    ("Notes उघडून नवीन नोट बनव", True, "Notes", "नवीन नोट बनव"),
    ("WhatsApp khol ke Mom ko call karo", True, "WhatsApp", "Mom ko call karo"),
])
def test_the_app_you_ask_for(text, complete, app, rest):
    found = find_opening(text, complete=complete, apps=APPS)
    assert found is not None and (found.app, found.rest) == (app, rest)


@pytest.mark.parametrize("text,complete", [
    ("open Notes", False),  # mid-sentence: maybe "Notes Pro"
    ("open Google", False), ("open Google", True),  # no app called Google
    ("open Safari instead", True),
    ("start a new note called groceries", True),
    ("What's the weather like today?", True),
    ("open my email", True),
    ("Don't open Notes", True),
    ("Spotify kholo", True),  # not installed
    ("Notes ke baare mein batao", True),
])
def test_nothing_opens(text, complete):
    assert find_opening(text, complete=complete, apps=APPS) is None


# ---- straight to the screen work ---------------------------------------------------------------------------

def assistant(tmp_path, reply="Sure.", **cfg):
    provider = ScriptedProvider(reply)
    buf = io.StringIO()
    a = Assistant(Config(home=tmp_path, dry_run=True, **cfg), provider, RecordingSpeaker(), Memory(tmp_path),
                  Console("Skipper", stream=buf))
    a.buf = buf
    a.apps = APPS
    a.screen_tasks = []
    a.on_screen = lambda task, look=False: a.screen_tasks.append(task) or "done"
    return a, provider


def printed(a):
    return a.buf.getvalue()


def test_open_and_more_goes_straight_to_the_screen(tmp_path):
    a, provider = assistant(tmp_path, control="live")
    assert a.handle("Rohit, open Notes and start a new note called Groceries")
    assert provider.calls == []  # no model call just to decide
    assert a.screen_tasks == ["Rohit, open Notes and start a new note called Groceries"]
    assert a.speaker.said == ["Opening Notes."]
    assert "would run: open_app Notes" in printed(a)
    assert a.history[-1]["content"].endswith(">> screen Rohit, open Notes and start a new note called Groceries")


def test_an_app_opened_while_you_talked_isnt_opened_again(tmp_path):
    a, provider = assistant(tmp_path, control="live")
    a.handle("open Notes and start a new note", opened="Notes")
    assert "open_app" not in printed(a) and a.screen_tasks == ["open Notes and start a new note"]


def test_just_opening_needs_no_model_and_no_screen(tmp_path):
    a, provider = assistant(tmp_path, control="live", reply_language="same")
    a.handle("Notes उघडा", language="mr")
    assert provider.calls == [] and a.screen_tasks == []
    assert a.speaker.said == ["Notes उघडत आहे."]


def test_her_answer_is_in_your_language(tmp_path):
    a, _ = assistant(tmp_path, control="live", reply_language="same")
    a.handle("WhatsApp kholo aur Mom ko message bhejo", language="hinglish")
    assert a.speaker.said == ["WhatsApp khol raha hoon."] and len(a.screen_tasks) == 1


def test_without_the_screen_the_model_decides_the_rest(tmp_path):
    a, provider = assistant(tmp_path, control="off")
    a.handle("open Notes and start a new note called Groceries")
    assert len(provider.calls) == 1 and a.screen_tasks == []


def test_other_requests_are_unchanged(tmp_path):
    a, provider = assistant(tmp_path, control="live")
    a.handle("what's the weather like today")
    a.handle("open Spotify and play something")  # not installed: the model decides, as before
    assert len(provider.calls) == 2 and a.screen_tasks == []


def test_with_actions_off_nothing_opens(tmp_path):
    a, provider = assistant(tmp_path, control="live", actions=False)
    a.handle("open Notes and start a note")
    assert len(provider.calls) == 1 and a.screen_tasks == []


# ---- the panel, end to end -----------------------------------------------------------------------------------

class TalkingMic:
    """Says "open Notes" (a pause), then the rest; the pause offers what was said so far."""

    rate = RATE

    def __init__(self, on_level):
        self.on_level, self.on_so_far = on_level, None
        self.vad = type("V", (), {"active": True, "spoken_ms": 3000.0})()
        self.stopped = False
        self._said = False

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def unmute(self):
        pass

    def get(self, timeout=None):
        if self._said:
            return None
        self._said = True
        if self.on_so_far is not None:
            self.on_so_far(b"\x00\x00" * RATE * 2, 1500.0, True)  # "Rohit, open Notes," then a pause
            time.sleep(0.3)  # you go on talking
        return b"\x00\x00" * RATE * 4  # the whole sentence


class ScriptSTT:
    live_ok = True
    last_language = "en"

    def __init__(self):
        self.read = []

    def transcribe(self, pcm, rate):
        s = len(pcm) / 2 / rate
        self.read.append(s)
        return "Rohit, open Notes," if s < 3 else "Rohit, open Notes and start a new note called Groceries."


class HearingView(FakeView):
    def hearing(self, text):
        self.calls.append(("hearing", text))


def panel(tmp_path, **cfg):
    made = []

    def make(config, console):
        a = Assistant(config, ScriptedProvider("Sure."), RecordingSpeaker(), Memory(tmp_path), console)
        a.apps = APPS
        a.screen_tasks = []
        a.on_screen = lambda task, look=False: a.screen_tasks.append(task) or "done"
        made.append(a)
        return a

    stt = ScriptSTT()
    view = HearingView()
    logged = []
    c = Controller(Config(home=tmp_path, dry_run=True, control="live", **cfg), view, make_assistant=make,
                   make_stt=lambda config: stt, make_mic=TalkingMic, log=logged.append)
    return c, view, made, stt, logged


def test_the_app_opens_while_you_are_still_talking(tmp_path):
    c, view, made, stt, logged = panel(tmp_path)
    assert c.listen()
    c.wait(3)
    assert ("hearing", "open Notes") in view.calls  # your words, as you spoke (his name taken off)
    assert any(line.startswith("opening Notes while you talk") for line in logged)
    assert ("note", "Opened Notes while you were talking") in view.calls
    a = made[0]
    assert a.screen_tasks == ["open Notes and start a new note called Groceries"]
    opens = [line for line in logged if "open_app Notes" in line]
    assert len(opens) == 1  # once, while you talked; not again at the end
    assert stt.read == [2.0, 4.0]


def test_start_while_you_talk_can_be_turned_off(tmp_path):
    c, view, made, stt, logged = panel(tmp_path, act_while_talking="off")
    c.listen()
    c.wait(3)
    assert not [x for x in view.calls if x[0] == "hearing"]
    assert stt.read == [4.0]  # read once, at the end, as before
    assert made[0].screen_tasks == ["open Notes and start a new note called Groceries"]
