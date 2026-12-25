"""His ears while he works: spoken yes/no, "stop", and "Rohit, ..." for a new task, in four languages."""

import queue
import threading
import time

import pytest
from test_agent import act, step
from test_app import FakeView
from test_full_access import full

from skipper.app.controller import Controller
from skipper.config import Config
from skipper.languages import is_stop, yes_or_no
from skipper.speech.ears import Ears


@pytest.mark.parametrize("text,answer", [
    ("Yes.", True), ("Yeah, go ahead", True), ("OK", True), ("No problem, go ahead", True),
    ("No.", False), ("Don't do it", False), ("Cancel", False),
    ("हाँ।", True), ("हाँ, कर दो", True), ("ठीक है", True), ("नहीं", False), ("मत करो", False),
    ("हो.", True), ("होय, कर", True), ("ठीक आहे", True), ("हरकत नाही", True), ("नाही", False), ("नको", False),
    ("Haan kar do", True), ("theek hai", True), ("nahi yaar", False), ("haan, mat karo", False), ("ruko", False),
    ("Thank you.", None), ("What?", None), ("", None),
])
def test_yes_or_no(text, answer):
    assert yes_or_no(text) is answer


@pytest.mark.parametrize("text,stop", [
    ("Stop!", True), ("wait wait", True), ("ruko ruko", True), ("bas", True), ("रुको", True), ("थांब", True),
    ("thamba", True), ("open Safari and wait for it to load", False), ("Thank you.", False), ("", False),
])
def test_is_stop(text, stop):
    assert is_stop(text) is stop


class Ear:
    def __init__(self):
        self.events = []
        self.ears = Ears(None, None, "rohit", on_stop=lambda: self.events.append("stop"),
                         on_redirect=lambda text, lang: self.events.append(("redirect", text, lang)),
                         on_answer=lambda yes: self.events.append(("answer", yes)),
                         on_refused_yes=lambda: self.events.append("refused"))


def test_stop_in_any_language_or_just_her_name():
    for said in ["Stop", "Rohit, stop", "ruko", "थांबा", "Rohit!", "अरे रोहित"]:
        e = Ear()
        assert e.ears.hear(said) == "stop", said
        assert e.events == ["stop"]


def test_a_new_task_needs_her_name():
    e = Ear()
    assert e.ears.hear("Rohit, open Safari instead", "en") == "redirect"
    assert e.events == [("redirect", "open Safari instead", "en")]
    e = Ear()
    assert e.ears.hear("Rohit, Notes kholo aur naya note banao", "en") == "redirect"
    assert e.events[0][2] == "hinglish"
    e = Ear()
    assert e.ears.hear("let's order pizza tonight") == "ignored"  # people talking near him
    assert e.events == []


def test_answers_while_she_asks():
    e = Ear()
    e.ears.expect(True)
    assert e.ears.hear("हो") == "answer"
    assert e.events == [("answer", True)]
    assert e.ears.hear("yes") != "answer"  # one answer per question
    e = Ear()
    e.ears.expect(True)
    assert e.ears.hear("the weather is nice") == "ignored"
    assert e.ears.hear("Rohit, nako") == "answer"
    assert e.events == [("answer", False)]


def test_a_spoken_yes_cant_spend_money_but_no_can_refuse():
    e = Ear()
    e.ears.expect(True, accept_yes=False)
    assert e.ears.hear("yes, place the order") == "refused"
    assert e.ears.hear("haan") == "refused"
    assert e.events == ["refused", "refused"]
    assert e.ears.hear("no") == "answer"
    assert e.events[-1] == ("answer", False)


def test_a_new_task_while_she_asks_is_a_no_and_the_new_task():
    e = Ear()
    e.ears.expect(True)
    assert e.ears.hear("Rohit, open Music instead", "en") == "redirect"
    assert e.events == [("answer", False), ("redirect", "open Music instead", "en")]


class ScriptedMic:
    rate = 16000

    def __init__(self):
        self.q = queue.Queue()
        self.muted = True
        self.stopped = False
        self.vad = None

    def say(self):
        self.q.put(b"\x01\x00" * 800)

    def start(self):
        pass

    def stop(self):
        self.stopped = True

    def unmute(self):
        self.muted = False

    def mute(self):
        self.muted = True

    def get(self, timeout=None):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None


class ScriptedSTT:
    name = "scripted"

    def __init__(self, *texts, language="en"):
        self.texts, self.last_language = list(texts), language

    def transcribe(self, pcm, rate):
        return self.texts.pop(0) if self.texts else ""


def test_the_ears_listen_until_closed_and_not_to_her_own_voice():
    mic, stt = ScriptedMic(), ScriptedSTT("stop")
    talking = [True]
    stops = []
    ears = Ears(mic, stt, "rohit", on_stop=lambda: stops.append(1), on_redirect=lambda *a: None,
                quiet=lambda: talking[0])
    ears.start()
    assert not mic.muted
    mic.say()  # heard while his own voice plays: dropped
    time.sleep(0.3)
    assert stops == [] and stt.texts == ["stop"]
    talking[0] = False
    mic.say()
    for _ in range(50):
        if stops:
            break
        time.sleep(0.02)
    assert stops == [1]
    ears.close()
    assert mic.muted and not ears.running


def test_saying_stop_stops_the_task_and_she_says_why(tmp_path):
    agent, brain, said, *_ = full(tmp_path, [step("Waiting.", [act("wait", amount=5)]), step("More.", status="done")])
    threading.Timer(0.2, lambda: agent.stop_by("you said stop")).start()
    started = time.monotonic()
    assert agent.run("wait a bit") == "stopped"
    assert time.monotonic() - started < 3
    assert said[-1] == "Stopped, you said stop. It's all yours."


def test_a_new_task_stops_her_quietly(tmp_path):
    agent, brain, said, *_ = full(tmp_path, [step("Waiting.", [act("wait", amount=5)]), step("More.", status="done")])
    threading.Timer(0.2, lambda: agent.stop_by(quietly=True)).start()
    assert agent.run("wait a bit") == "stopped"
    assert not any("Stopped" in s for s in said)


# ---- in the panel ----------------------------------------------------------------------------


class FakeAgent:
    def __init__(self):
        self.stop = threading.Event()
        self.reason = None
        self.paused = None
        self.lang = "hi"

    def pause_by(self, reason="you asked me to wait"):
        self.paused = reason
        self.stop.set()  # (the real one waits for carry on; enough here to end the test's task)
        return True

    def stop_by(self, reason="", quietly=False):
        self.reason = (reason, quietly)
        self.stop.set()


class Speaker:
    busy = False
    last_spoke = 0.0

    def stop(self):
        pass


class WorkingAssistant:
    """"work" acts until stopped; "pay" asks a money question; anything else is a quick reply."""

    def __init__(self, cfg, out, log):
        self.cfg, self.out, self.log = cfg, out, log
        self.speaker = Speaker()
        self.history = []
        self._agent = FakeAgent()

    def stop_screen(self, reason="", quietly=False):
        self._agent.stop_by(reason, quietly)

    def pause_screen(self, reason="you asked me to wait"):
        return self._agent.pause_by(reason)

    def handle(self, text, language=""):
        self.log.append((text, language))
        if text in {"work", "pay"}:
            self._agent.stop.clear()
            self.on_screen_change(True)
            try:
                if text == "pay":
                    self.out.her("Ok?" if self.confirm("Shall I place the order for ₹4,999?") else "Won't.")
                else:
                    self._agent.stop.wait(5)
            finally:
                self.on_screen_change(False)
        else:
            self.out.her(f"done: {text}")
        return True


def panel(tmp_path, stt, mic, voice=True):
    (tmp_path / "mic-ok").touch() if voice else None
    view = FakeView()
    log = []
    made = []

    def make(cfg, out):
        made.append(WorkingAssistant(cfg, out, log))
        return made[-1]

    c = Controller(Config(home=tmp_path), view, make_assistant=make, make_stt=lambda cfg: stt,
                   make_mic=lambda on_level: mic)
    return c, view, log, made


def wait_for(cond, s=3.0):
    end = time.monotonic() + s
    while time.monotonic() < end and not cond():
        time.sleep(0.02)
    return cond()


def test_in_the_panel_saying_skipper_and_a_task_redirects_her(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("Rohit, open Safari instead")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.submit("work")
    assert wait_for(lambda: c.state == "acting")
    assert view.voice is True
    mic.say()
    c.wait(5)
    assert log == [("work", ""), ("open Safari instead", "en")]
    assert made[0]._agent.reason == ("", True)  # stopped quietly
    assert ("you", "open Safari instead") in view.calls and ("her", "done: open Safari instead") in view.calls
    assert mic.stopped and view.voice is False and c.state == "idle"


def test_in_the_panel_saying_stop_stops_her(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("बस", language="hi")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.submit("work")
    assert wait_for(lambda: c.state == "acting")
    mic.say()
    c.wait(5)
    assert made[0]._agent.reason == ("you said stop", False) and made[0]._agent.paused is None
    assert log == [("work", "")]


def test_in_the_panel_saying_ruko_pauses_him_instead(tmp_path, monkeypatch):
    """Review N1: "wait", "ruko", "थांबा" pause him until you say carry on; "stop" and "bas" end the task."""
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("रुको", language="hi")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.submit("work")
    assert wait_for(lambda: c.state == "acting")
    mic.say()
    c.wait(5)
    assert made[0]._agent.paused == "you asked me to wait" and made[0]._agent.reason is None


def test_in_the_panel_money_needs_the_button_not_a_spoken_yes(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("haan", "yes")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.submit("pay")
    assert view.asked.wait(3)
    mic.say()
    mic.say()
    # the task was in Hindi, so the hint is too: "पैसे ख़र्च करने के लिए Yes पर क्लिक कीजिए..."
    assert wait_for(lambda: sum(1 for k, t in view.calls if k == "note" and "Yes पर क्लिक" in t) == 2)
    assert c.state == "asking"
    c.answer(True)  # the Yes button
    c.wait(5)
    assert ("her", "Ok?") in view.calls


def test_in_the_panel_a_spoken_no_answers(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("नाही")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.submit("pay")
    assert view.asked.wait(3)
    mic.say()
    c.wait(5)
    assert ("her", "Won't.") in view.calls


def test_no_ears_until_the_microphone_has_worked_here(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("stop")
    c, view, log, made = panel(tmp_path, stt, mic, voice=False)
    c.submit("work")
    assert wait_for(lambda: c.state == "acting")
    assert not getattr(view, "voice", False) and mic.muted
    c.stop()
    c.wait(5)


def test_ears_can_be_turned_off(tmp_path, monkeypatch):
    monkeypatch.delenv("SKIPPER_APP_BUNDLE", raising=False)
    mic, stt = ScriptedMic(), ScriptedSTT("stop")
    c, view, log, made = panel(tmp_path, stt, mic)
    c.cfg.listen_while_working = "off"
    c.submit("work")
    assert wait_for(lambda: c.state == "acting")
    assert mic.muted
    c.stop()
    c.wait(5)


# ---- hands-free mode (`skipper`) -------------------------------------------------------------------


class VoiceAssistant:
    def __init__(self):
        self._agent = FakeAgent()
        self._agent.lang = "en"
        self.stopped = []

    def stop_screen(self, reason="", quietly=False):
        self.stopped.append((reason, quietly))


class VoiceSpeaker:
    busy = False
    last_spoke = 0.0

    def stop(self):
        pass


class Out:
    def __init__(self):
        self.lines = []

    def info(self, text):
        self.lines.append(text)


def test_hands_free_a_new_task_waits_for_the_current_one(tmp_path):
    from skipper.listen import _give_ears

    mic, stt = ScriptedMic(), ScriptedSTT("Rohit, open Music instead")
    a, pending = VoiceAssistant(), []
    _give_ears(a, VoiceSpeaker(), stt, Config(home=tmp_path), Out(), mic, pending)
    a.on_screen_change(True)
    mic.say()
    assert wait_for(lambda: pending)
    a.on_screen_change(False)
    assert pending == [("open Music instead", "en")] and a.stopped == [("", True)] and mic.muted


def test_hands_free_answer_by_voice(tmp_path, capsys):
    from skipper.listen import _give_ears

    mic, stt = ScriptedMic(), ScriptedSTT("होय")
    a = VoiceAssistant()
    _give_ears(a, VoiceSpeaker(), stt, Config(home=tmp_path), Out(), mic, [])
    a.on_screen_change(True)
    threading.Timer(0.2, mic.say).start()
    assert a.confirm("Delete the old notes?") is True
    a.on_screen_change(False)
    assert "yes (said)" in capsys.readouterr().out


def test_hands_free_money_needs_a_typed_y(tmp_path):
    from skipper.listen import answer_by_voice_or_typing

    q = queue.Queue()
    assert answer_by_voice_or_typing(q, timeout=0.3) is False  # silence is no
    q.put(False)
    assert answer_by_voice_or_typing(q, timeout=2) is False
    out = Out()
    from skipper.listen import _give_ears

    mic, stt = ScriptedMic(), ScriptedSTT("yes")
    a = VoiceAssistant()
    _give_ears(a, VoiceSpeaker(), stt, Config(home=tmp_path), out, mic, [])
    a.on_screen_change(True)
    threading.Timer(0.2, mic.say).start()
    started = time.monotonic()
    result = []
    t = threading.Thread(target=lambda: result.append(a.confirm("Place the order for ₹4,999?")))
    t.start()
    assert wait_for(lambda: any("type y" in line for line in out.lines))
    assert not result and time.monotonic() - started < 3  # a spoken yes didn't answer it
    a.on_screen_change(False)  # his task ended: the question counts as no
    t.join(2)
    assert result == [False]


# ---- short words, read twice, and only a clear yes counts ------------------------------------------


def test_a_yes_must_be_heard_clearly_but_a_no_need_not():
    e = Ear()
    e.ears.expect(True)
    assert e.ears.hear("Okay.", "en", -0.6) == "ignored"  # how noise sounds to Whisper
    assert e.events == []
    assert e.ears.hear("No.", "en", -0.9) == "answer"
    assert e.events == [("answer", False)]


def test_the_second_reading_of_a_short_word_counts_only_for_answers_and_stop():
    e = Ear()
    e.ears.expect(True)
    # "हो" read plainly as "Bye.", then primed as "हो."
    assert e.ears.hear_any([("Bye.", "en", -1.06), ("हो.", "mr", -0.19)]) == "answer"
    assert e.events == [("answer", True)]
    e = Ear()
    assert e.ears.hear_any([("Look.", "en", -0.6), ("बस।", "hi", -0.1)]) == "stop"
    e = Ear()  # a primed reading can't start a new task
    assert e.ears.hear_any([("Notes, Callow.", "en", -0.3), ("Rohit, Notes kholo", "en", -0.1)]) == "ignored"
    assert e.events == []
    e = Ear()  # the plain reading wins when it already means something
    e.ears.expect(True)
    assert e.ears.hear_any([("नहीं.", "hi", -0.08), ("हाँ", "hi", -0.1)]) == "answer"
    assert e.events == [("answer", False)]


def test_ears_use_the_two_readings_from_whisper(tmp_path):
    class TwoReadings(ScriptedSTT):
        def transcribe_for_ears(self, pcm, rate, among):
            assert among == ("en", "hi", "mr")
            return [("Bye.", "en", -1.0), ("नको.", "mr", -0.06)]

    mic, answers = ScriptedMic(), []
    ears = Ears(mic, TwoReadings(), "rohit", on_stop=lambda: None, on_redirect=lambda *a: None,
                on_answer=answers.append, languages=("en", "hi", "mr"))
    ears.start()
    ears.expect(True)
    mic.say()
    assert wait_for(lambda: answers)
    ears.close()
    assert answers == [False]


def test_ears_languages():
    from skipper.speech.ears import ears_languages

    assert ears_languages("") == ("en", "hi", "mr")
    assert ears_languages("hinglish") == ("en", "hi", "mr")
    assert ears_languages("ta") == ("en", "hi", "mr", "ta")


def test_the_priming_words_are_ones_she_understands():
    from skipper.speech.stt import EARS_PROMPTS

    for lang, prompt in EARS_PROMPTS.items():
        for word in prompt.replace("।", ".").split("."):
            word = word.strip()
            if word and word.lower() not in {"rohit", "रोहित"}:
                assert yes_or_no(word) is not None or is_stop(word), (lang, word)
