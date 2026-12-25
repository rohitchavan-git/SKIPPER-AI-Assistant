"""Typing to him while he works: your keyboard stays in his bar, his keys go straight to the app he
works in, and what you type stops him, answers him, redirects him or joins his task."""

import io
import os
import threading
import time

import pytest
from test_agent import act, make, step
from test_app import FakeSpeaker, FakeView

from skipper.app.controller import Controller
from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.memory import Memory
from skipper.screen.hands import MacHands, RecordingHands, system_shortcut

# ---- his hands: where his keys go ------------------------------------------------------------------


class FakeMac:
    MOUSE_MOVED, LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, LEFT_DRAGGED = 5, 1, 2, 3, 4, 6
    BUTTON_LEFT, BUTTON_RIGHT = 0, 1

    def __init__(self, front=4242):
        self.front = front
        self.sent = []  # ("all", event) or (pid, event)

    def key_event(self, code, down, flags=0, text=""):
        return ("key", code, down, flags, text)

    def mouse_event(self, kind, x, y, button=0, clicks=0):
        return ("mouse", kind)

    def post(self, event):
        self.sent.append(("all", event))

    def post_to(self, pid, event):
        self.sent.append((pid, event))

    def front_pid(self):
        return self.front

    def cursor(self):
        return (0.0, 0.0)


class Bar:
    def __init__(self, has_keys=True):
        self.has_keys = has_keys
        self.calls = []

    def in_bar(self):
        return self.has_keys

    def take_back(self):
        self.calls.append("take back")

    def give_back(self):
        self.calls.append("give back")
        self.has_keys = False


def hands(bar=None, front=4242):
    h = MacHands.__new__(MacHands)  # no real Mac
    h.mac, h.keyboard, h.busy, h.last = FakeMac(front), bar, False, (0.0, 0.0)
    h.glide_s, h.keep_pointer, h._ax, h._ax_failed = 0.0, True, None, True
    return h


def where(h):
    return {to for to, _ in h.mac.sent}


def test_while_you_type_to_her_her_typing_goes_straight_to_the_app():
    h = hands(Bar())
    h.type_text("Milk\n")
    assert where(h) == {4242} and len(h.mac.sent) == 10  # 5 keys, down and up


def test_otherwise_her_keys_go_the_usual_way():
    for h in (hands(Bar(has_keys=False)), hands(None)):
        h.type_text("hi")
        h.press("cmd+n")
        assert where(h) == {"all"}


def test_her_shortcuts_go_straight_to_the_app_too():
    h = hands(Bar())
    h.press("cmd+n")
    assert h.mac.sent[0] == (4242, ("key", 45, True, 0x100000, ""))


def test_a_shortcut_only_macos_answers_gives_the_keyboard_back_first():
    bar = Bar()
    h = hands(bar)
    h.press("cmd+space")
    assert bar.calls == ["give back"] and where(h) == {"all"}


def test_never_to_skipper_itself():
    h = hands(Bar(), front=os.getpid())
    h.type_text("a")
    assert where(h) == {"all"}


def test_after_her_real_click_your_keyboard_goes_back_to_her_bar():
    bar = Bar()
    h = hands(bar)
    assert h.click(10, 10) == "clicked"
    h.drag(1, 1, 5, 5)
    assert bar.calls == ["take back", "take back"]
    h.keys_back()
    assert bar.calls == ["take back"] * 3
    quiet = Bar(has_keys=False)
    h = hands(quiet)
    h.click(10, 10)
    h.keys_back()
    assert quiet.calls == []


@pytest.mark.parametrize("combo,system", [
    ("cmd+tab", True), ("cmd+space", True), ("ctrl+left", True), ("cmd+shift+4", True), ("cmd+alt+esc", True),
    ("cmd+n", False), ("cmd+a", False), ("return", False), ("cmd+shift+n", False), ("ctrl+a", False),
])
def test_which_shortcuts_only_macos_answers(combo, system):
    assert system_shortcut(combo) is system


# ---- the agent: what you typed joins his task ------------------------------------------------------------

def typing_at(agent, brain, call, text):
    """You type `text` while he thinks about step `call`."""
    plain = brain.step

    def thinking(*a):
        out = plain(*a)
        if len(brain.calls) == call:
            assert agent.tell(text)
        return out

    brain.step = thinking


def test_she_reads_what_you_typed_before_her_next_step(tmp_path):
    agent, brain, said, logged, asked, commands = make(
        tmp_path, [step("Typing the list.", [act("type", text="Milk")]), step("Done.", status="done")])
    typing_at(agent, brain, 1, "add butter too")
    assert agent.run("make a grocery note") == "done"
    assert 'add butter too' not in brain.calls[0]["prompt"]
    later = brain.calls[1]["prompt"]
    assert 'While you worked, the user typed' in later and '- "add butter too"' in later
    assert 'the user typed to you: "add butter too"' in later
    assert "you typed: add butter too" in logged


def test_she_isnt_done_while_something_you_typed_is_unread(tmp_path):
    agent, brain, *_ = make(tmp_path, [step("Done.", status="done")])
    typing_at(agent, brain, 1, "and make it bold")
    assert agent.run("write a title") == "done"
    assert len(brain.calls) == 2 and "and make it bold" in brain.calls[1]["prompt"]
    assert agent.take_told() == []


def test_typing_when_shes_not_working_is_turned_down(tmp_path):
    agent, brain, *_ = make(tmp_path, [step("Done.", status="done")], control="guide")
    assert not agent.tell("hello")
    typing_at(agent, brain, 1, "one more thing")
    agent.run("where is the Wi-Fi menu", look=True)  # a question about the screen: done after one step
    assert agent.take_told() == ["one more thing"]  # it will be a request of its own


def test_the_assistant_hands_her_the_bar(tmp_path):
    a = Assistant(Config(home=tmp_path, dry_run=True, control="live"), None, FakeSpeaker(), Memory(tmp_path),
                  Console("Skipper", stream=io.StringIO()))
    bar = Bar()
    a.keyboard = bar
    assert isinstance(a.screen_agent().hands, RecordingHands) and a.screen_agent().hands.keyboard is bar
    assert not a.tell_screen("hello")  # not working on screen now


# ---- the panel: what you type while he works ---------------------------------------------------------------

class WorkingAssistant:
    """"screen ..." works on screen until `gate`; "screen ask ..." asks first; else answers at once."""

    def __init__(self, cfg, console, gate):
        self.cfg, self.out, self.gate = cfg, console, gate
        self.speaker = FakeSpeaker()
        self.history, self.handled, self.told, self.stopped = [], [], [], []
        self._agent = None
        self.keyboard = None
        self.acting = False
        self.answers = []

    def handle(self, text, language="", opened=""):
        self.handled.append((text, language))
        if text.startswith("screen"):
            self.on_screen_change(True)
            self.acting = True
            if text.startswith("screen ask"):
                self.answers.append(self.confirm(text[len("screen ask "):]))
            else:
                self.gate.wait(3)
            self.acting = False
            self.on_screen_change(False)
        return True

    def tell_screen(self, text):
        if not self.acting:
            return False
        self.told.append(text)
        return True

    def stop_screen(self, reason="", quietly=False):
        self.stopped.append(quietly)
        self.gate.set()

    def pause_screen(self, reason="you asked me to wait"):
        if not self.acting:
            return False
        self.paused = getattr(self, "paused", 0) + 1
        self.on_turn("yours", 0)
        return True

    def carry_on_screen(self):
        if not self.acting:
            return False
        self.carried = getattr(self, "carried", 0) + 1
        self.on_turn("back", 0)
        return True


class BarView(FakeView):
    def in_bar(self):
        return True

    def take_back(self):
        pass

    def give_back(self):
        pass


def working(tmp_path, view=None):
    gate = threading.Event()
    made = []

    def make_assistant(cfg, console):
        made.append(WorkingAssistant(cfg, console, gate))
        return made[-1]

    view = view or FakeView()
    c = Controller(Config(home=tmp_path), view, make_assistant=make_assistant)
    return c, view, made, gate


def until(check, timeout=2.0):
    end = time.monotonic() + timeout
    while not check():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.01)


def test_what_you_type_joins_the_task_she_is_doing(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    assert c.submit("add butter too")
    assert made[0].told == ["add butter too"]
    assert ("note", "Added to what I'm doing: add butter too") in view.calls
    gate.set()
    c.wait(2)
    assert [h[0] for h in made[0].handled] == ["screen make a grocery note"]  # no new request


def test_in_hinglish_she_answers_in_hinglish(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.cfg.reply_language = "same"  # Reply language: same as you speak
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    c.submit("butter bhi add karo")
    assert ("note", "Kaam mein add kar liya: butter bhi add karo") in view.calls
    gate.set()
    c.wait(2)


def test_typing_stop_is_the_stop_button(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    c.submit("stop")
    assert made[0].speaker.stopped == 1 and ("note", "Stopped.") in view.calls and made[0].told == []
    gate.set()
    c.wait(2)


def test_typing_her_name_and_a_task_is_a_new_task_instead(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    c.submit("Rohit, open Safari instead")
    c.wait(2)
    assert made[0].stopped == [True]  # stopped quietly: the new task follows
    assert [h[0] for h in made[0].handled] == ["screen make a grocery note", "open Safari instead"]


def test_you_can_type_yes_or_no_to_her_question(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen ask Send the email?")
    until(lambda: view.asked.is_set())
    c.submit("haan")
    c.wait(2)
    assert made[0].answers == [True]


def test_typing_yes_doesnt_spend_money(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen ask Place the order for ₹4,999?")
    until(lambda: view.asked.is_set())
    c.submit("yes")
    assert ("note", "To spend money, click Yes. Saying no works.") in view.calls
    c.answer(False)
    c.wait(2)
    assert made[0].answers == [False]


def test_something_else_while_she_asks_is_a_no_and_joins_the_task(tmp_path):
    """"No, the red one": a no to this click, and he reads what to do instead before his next step (F8)."""
    c, view, made, gate = working(tmp_path)
    c.submit("screen ask Click the blue one?")
    until(lambda: view.asked.is_set())
    c.submit("no, the red one")
    c.wait(2)
    assert made[0].answers == [False] and made[0].told == ["no, the red one"]
    assert [h[0] for h in made[0].handled] == ["screen ask Click the blue one?"]  # not a new request
    assert ("note", "Added to what I'm doing: no, the red one") in view.calls


def test_something_else_while_she_asks_outside_screen_work_comes_next(tmp_path):
    c, view, made, gate = working(tmp_path)
    made_assistant = c.assistant()
    made_assistant.tell_screen = lambda text: False  # a question that isn't about screen work
    c.submit("screen ask Send the email?")
    until(lambda: view.asked.is_set())
    c.submit("change the subject to Hello first")
    c.wait(2)
    assert made[0].answers == [False]
    assert [h[0] for h in made[0].handled][-1] == "change the subject to Hello first"


def test_a_plain_no_is_only_a_no(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen ask Click the blue one?")
    until(lambda: view.asked.is_set())
    c.submit("no thanks")
    c.wait(2)
    assert made[0].answers == [False] and made[0].told == []


def test_esc_while_she_asks_is_no_and_only_then(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.esc_while_asking()  # nothing asked: nothing answered
    c.submit("screen ask Delete the file?")
    until(lambda: view.asked.is_set())
    c.esc_while_asking()
    c.wait(2)
    assert made[0].answers == [False]


def test_what_she_had_no_time_to_read_comes_next(tmp_path):
    class Agent:
        def __init__(self):
            self.left = ["add butter too"]

        def take_told(self):
            left, self.left = self.left, []
            return left

    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    made[0]._agent = Agent()
    gate.set()
    c.wait(2)
    assert [h[0] for h in made[0].handled] == ["screen make a grocery note", "add butter too."]


def test_the_panel_hands_her_its_bar(tmp_path):
    c, view, made, gate = working(tmp_path, BarView())
    c.submit("hello")
    c.wait(2)
    assert made[0].keyboard is view
    c2, view2, made2, _ = working(tmp_path)
    c2.submit("hello")
    c2.wait(2)
    assert made2[0].keyboard is None


def test_typing_wait_pauses_him_and_carry_on_or_return_goes_on(tmp_path):
    """F7 / review N1: "wait" pauses (Your turn); "carry on", or Return on an empty field, carries on."""
    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    c.submit("ruko")
    assert made[0].paused == 1 and c.state == "paused" and made[0].stopped == []
    c.submit("aage karo")
    assert made[0].carried == 1 and c.state == "acting"
    c.submit("wait")
    assert c.typed_while_busy("") and made[0].carried == 2  # Return on an empty field
    c.submit("hold on")
    c.submit("use the second account")  # what to change: he reads it, and goes on
    assert made[0].told == ["use the second account"] and made[0].carried == 3
    c.submit("stop")
    gate.set()
    c.wait(2)
    assert ("note", "Stopped.") in view.calls  # "stop" still ends the task


def test_the_countdown_shows_in_the_panel(tmp_path):
    c, view, made, gate = working(tmp_path)
    c.submit("screen make a grocery note")
    until(lambda: c.state == "acting")
    c._on_turn("waiting")
    assert c.state == "paused"
    c._on_turn("counting", 3)
    assert ("progress", "⏱ Carrying on in 3… move the mouse to keep the computer") in view.calls
    c._on_turn("back")
    assert c.state == "acting" and ("progress", "") in view.calls
    gate.set()
    c.wait(2)
