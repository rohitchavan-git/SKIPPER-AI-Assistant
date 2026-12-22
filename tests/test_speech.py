import array
import math
import threading
import time

from friday.listen import find_wake
from friday.speech.tts import Speaker, parse_say_voices, voice_base
from friday.speech.vad import EnergyVAD

RATE = 16000


def tone(ms, db):
    n = int(RATE * ms / 1000)
    amp = 32767 * 10 ** (db / 20) * math.sqrt(2)
    return array.array("h", (int(amp * math.sin(2 * math.pi * 220 * i / RATE)) for i in range(n))).tobytes()


def feed(vad, pcm, frame_ms=30):
    step = int(RATE * frame_ms / 1000) * 2
    events = []
    for i in range(0, len(pcm), step):
        events += vad.push(pcm[i : i + step])
    return events


def test_vad_finds_one_utterance_in_noise():
    vad = EnergyVAD(rate=RATE)
    audio = tone(1000, -65) + tone(900, -20) + tone(1200, -65)
    events = feed(vad, audio)
    kinds = [k for k, _ in events]
    assert kinds == ["start", "end"]
    utterance = events[1][1]
    assert 0.9 < len(utterance) / 2 / RATE < 2.2  # the speech, its pre-roll and the hangover


def test_vad_ignores_a_short_click():
    vad = EnergyVAD(rate=RATE)
    assert [k for k, _ in feed(vad, tone(600, -65) + tone(60, -15) + tone(1500, -65))] == []


def test_wake_word():
    assert find_wake("Friday, open Safari", "friday") == (True, "open Safari")
    assert find_wake("hey fryday what's the time", "friday") == (True, "what's the time")
    assert find_wake("What's the weather, Friday?", "friday") == (True, "What's the weather")
    assert find_wake("Friday.", "friday") == (True, "")
    assert find_wake("let's order pizza", "friday") == (False, "let's order pizza")


class FakeClip:
    def __init__(self, log, text, seconds):
        self.log, self.text, self.seconds = log, text, seconds
        self.stopped = threading.Event()

    def play(self):
        self.log.append(self.text)
        self.stopped.wait(self.seconds)

    def stop(self):
        self.stopped.set()

    def discard(self):
        pass


class FakeEngine:
    name = "fake"

    def __init__(self, seconds=0.0):
        self.played = []
        self.seconds = seconds

    def describe(self):
        return "fake"

    def prepare(self, text):
        return FakeClip(self.played, text, self.seconds)


def test_speaker_keeps_order():
    engine = FakeEngine()
    s = Speaker(engine)
    for t in ["one", "two", "three"]:
        s.say(t)
    assert s.wait(2)
    assert engine.played == ["one", "two", "three"]


def test_speaker_stop_drops_the_queue():
    engine = FakeEngine(seconds=5)
    s = Speaker(engine)
    for t in ["one", "two", "three"]:
        s.say(t)
    time.sleep(0.1)
    started = time.monotonic()
    s.stop()
    assert s.wait(2)
    assert time.monotonic() - started < 1
    assert engine.played == ["one"]
    assert not s.busy


def test_voice_names_in_both_locales():
    listing = (
        "Moira               en_IE    # Hello! My name is Moira.\n"
        "Moira (English (Ireland)) en_IE    # Hello! My name is Moira.\n"  # one space before the locale
        "Rishi (English (India)) en_IN    # Hello! My name is Rishi.\n"
    )
    voices = parse_say_voices(listing)
    assert [voice_base(n) for n, _ in voices] == ["Moira", "Moira", "Rishi"]
    assert voices[2] == ("Rishi (English (India))", "en_IN")
