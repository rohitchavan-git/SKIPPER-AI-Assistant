"""Settings > Listen for the wake word: "Rohit, open Notes" with nothing pressed."""

import threading
import time

import pytest
from test_app import FakeAssistant, FakeView

from skipper.app.controller import Controller
from skipper.app.settings import SETTINGS
from skipper.app.wake_watch import WakeWatch, on_this_mac
from skipper.config import Config


class Ears:
    name, live_ok, last_language = "mlx:turbo", True, "en"

    def __init__(self):
        self.read = []

    def transcribe(self, pcm, rate):
        self.read.append(pcm.decode())
        return pcm.decode()


class Room:
    """A microphone that hears `pieces`, one after the other, when it isn't muted."""

    rate, talking = 16000, False

    def __init__(self, *pieces):
        self.pieces, self.muted, self.stopped, self.opened, self.level = list(pieces), True, 0, 0, None

    def start(self):
        self.opened += 1

    def stop(self):
        self.stopped += 1

    def mute(self):
        self.muted = True

    def unmute(self):
        self.muted = False

    def get(self, timeout=None):
        time.sleep(0.005)
        if self.level:
            self.level(0.2)
        return self.pieces.pop(0).encode() if self.pieces and not self.muted else None


def until(cond, s=3.0):
    end = time.monotonic() + s
    while time.monotonic() < end and not cond():
        time.sleep(0.01)
    return cond()


def watching(room, stt=None, hush=lambda: False, **kw):
    got, called, notes, logged = [], [], [], []
    stt = stt or Ears()

    def make(level):
        room.level = level
        return room

    w = WakeWatch(Config(wake_word="rohit"), make, lambda: stt, hush, lambda r, lang: got.append(r), called.append,
                  note=notes.append, log=logged.append, is_locked=kw.pop("is_locked", lambda: False), **kw)
    w.called_s = 0.3
    w.start()
    return w, got, called, notes, logged


def test_only_what_is_for_him_goes_further():
    room = Room("the doctor said it is serious", "Rohit, open Notes", "and then we went home")
    w, got, called, notes, logged = watching(room)
    assert until(lambda: got and not room.pieces)
    time.sleep(0.05)
    w.close()
    assert got == ["open Notes"] and called == [] and notes == [] and room.stopped == 1
    assert not any("doctor" in line or "home" in line for line in logged)  # never written down


def test_his_name_alone_then_the_request():
    w, got, called, *_ = watching(Room("Rohit?", "open Safari"))
    assert until(lambda: got)
    w.close()
    assert got == ["open Safari"] and called == [True, False]


def test_his_name_and_then_nothing():
    w, got, called, *_ = watching(Room("Hey Rohit"))
    assert until(lambda: called == [True, False])
    w.close()
    assert got == []


@pytest.mark.parametrize("why", ["busy", "locked"])
def test_never_while_hes_busy_or_the_mac_is_locked(why):
    room, stt = Room("Rohit, open Notes"), Ears()
    w, got, *_ = watching(room, stt, hush=lambda: why == "busy", is_locked=lambda: why == "locked")
    time.sleep(0.3)
    w.close()
    assert got == [] and stt.read == [] and room.muted


def test_nothing_of_the_room_goes_to_a_service():
    class Cloud(Ears):
        name, live_ok = "sarvam", False

    stt = Cloud()
    w, got, _, notes, _ = watching(Room("Rohit, open Notes"), stt)
    assert until(lambda: not w.running)
    assert got == [] and stt.read == [] and "on this Mac" in notes[0]
    assert not on_this_mac(stt) and on_this_mac(Ears())


def test_a_missing_microphone_is_said_once_and_a_deaf_one_opened_again():
    def broken(level):
        raise RuntimeError("no microphone")

    notes = []
    w = WakeWatch(Config(), broken, Ears, lambda: False, lambda *a: None, note=notes.append, is_locked=lambda: False)
    w.retry_s = 0.01
    w.start()
    time.sleep(0.2)
    w.close()
    assert len(notes) == 1 and "no microphone" in notes[0]

    room = Room()
    w = WakeWatch(Config(), lambda level: room, Ears, lambda: False, lambda *a: None, is_locked=lambda: False)
    w.deaf_s = 0.05  # this microphone never reports a sound level
    w.start()
    assert until(lambda: room.opened >= 2)
    w.close()


def test_the_panel_answers_when_you_call(tmp_path):
    view, room, gate = FakeView(), Room("Rohit, first", "Rohit, second"), threading.Event()
    made = []

    def make(cfg, out):
        made.append(FakeAssistant(cfg, out))
        return made[-1]

    def mic(level):
        room.level = level
        return room

    c = Controller(Config(home=tmp_path, wake_word="rohit"), view, make_assistant=make, make_stt=lambda cfg: Ears(),
                   make_mic=mic)
    c.listen_for_name()
    assert c._wake is None  # off unless you turn it on
    c.update("hands_free", "on")
    assert until(lambda: ("you", "first") in view.calls and ("you", "second") in view.calls)
    c.update("hands_free", "off")
    gate.set()
    assert c._wake is None and room.stopped == 1
    c.wait(2)


def test_its_in_settings_and_off_at_first():
    s = next(s for s in SETTINGS if s.field == "hands_free")
    assert s.choices[0][1] == "off" == Config().hands_free and s.env == "SKIPPER_HANDS_FREE"


@pytest.mark.parametrize("heard, wanted", [
    ("Hi Rohit", ""), ("Hi, Rohit.", ""), ("Hi Rohit, open Notes", "open Notes"), ("Hi. Rohit. Open Notes.", "Open Notes"),
    ("High Rohit open Notes", "open Notes"), ("Hai Rohit, open Notes", "open Notes"), ("Hirohit, open Notes", "open Notes"),
    ("Hirohito, open Notes", "open Notes"),
    ("High Row Hit, Open Notes.", "Open Notes"), ("हाय रोहित, नोट्स उघड", "नोट्स उघड"), ("हाय रोहित", ""),
    ("हायरोहित नोट्स उघड", "नोट्स उघड"), ("Rohit, open Notes", "open Notes"), ("mausam kaisa hai Rohit", "mausam kaisa hai"),
])
def test_hi_rohit_however_its_written(heard, wanted):
    from skipper.wake import find_wake

    assert find_wake(heard, "rohit") == (True, wanted)


def test_hi_alone_or_to_someone_else_isnt_for_him():
    from skipper.wake import clean_wake_word, find_wake

    for said in ("hi there", "Hi Rahul", "high time we left", "history", "हाय राम"):
        assert not find_wake(said, "rohit")[0], said
    assert clean_wake_word("Hi, Rohit") == ("rohit", "") == clean_wake_word("Hi Rohit")
