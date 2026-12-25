"""F7, taking over safely (review S1, R3, P5, N1): after you take over he goes on by himself only in his own
app with no password field focused, after a countdown you can cancel; otherwise it's your turn until you click
Carry on, and he takes no screenshot meanwhile. "Wait" pauses him; "stop" ends the task."""

import threading
import time
from types import SimpleNamespace

import pytest

from skipper.languages import is_carry_on, is_pause, is_stop
from skipper.screen.hands import RecordingHands
from skipper.screen.watch import Watchdog

from test_agent import act, make, step


class Grabbed(RecordingHands):
    """You grab the mouse right after his first click, and maybe switch app or click into a password field."""

    def __init__(self, then_front="Notes", then_focused=None):
        super().__init__((10, 10))
        self.front = "Notes"
        self.then_front, self.then_focused = then_front, then_focused

    def click(self, *a, **k):
        result = super().click(*a, **k)
        if not getattr(self, "grabbed", False):
            self.grabbed = True
            self._pos = (900, 900)
            self.front, self.focused = self.then_front, self.then_focused
        return result


def agent_for(tmp_path, hands):
    agent, brain, said, logged, asked, commands = make(
        tmp_path, [step("", [act("click", 1, 1), act("wait", amount=1), act("click", 2, 2)]),
                   step("Done.", status="done")],
        hands=hands, watchdog_factory=lambda stop, h: Watchdog(stop, h, interval=0.005))
    agent.resume_after_s, agent.poll_s, agent.app_wait_s = 0.04, 0.003, 0.2
    turns = []
    agent.on_turn = lambda kind, n=0: turns.append((kind, n))
    return agent, brain, said, logged, commands, turns


def resume_when(agent, check, timeout=3.0):
    def go():
        end = time.monotonic() + timeout
        while not check() and time.monotonic() < end:
            time.sleep(0.005)
        time.sleep(0.05)
        agent.resume()
    threading.Thread(target=go, daemon=True).start()


def test_in_his_own_app_he_counts_down_then_carries_on(tmp_path):
    agent, brain, said, logged, _, turns = agent_for(tmp_path, Grabbed())
    assert agent.run("click twice") == "done"
    assert turns[0] == ("waiting", 0) and [n for k, n in turns if k == "counting"][:3] == [3, 2, 1]
    assert turns[-1] == ("back", 0) and "Carrying on." in said
    assert len(brain.calls) == 2  # one look before, one after


def test_in_another_app_it_is_your_turn_and_he_takes_no_screenshot(tmp_path):
    agent, brain, said, logged, commands, turns = agent_for(tmp_path, Grabbed(then_front="Mail"))
    looks = []
    resume_when(agent, lambda: ("yours", 0) in turns and not looks.append(len(brain.calls)))
    assert agent.run("click twice") == "done"
    assert "Your turn. I'll look again only when you click Carry on." in said
    assert any("Mail is in front, not Notes" in line for line in logged)
    assert ("counting", 3) not in turns  # no countdown in someone else's app
    assert looks and looks[0] == 1  # no look while it was your turn
    assert commands == ["open_app Notes"]  # you said carry on in Mail: his app comes forward first


def test_a_focused_password_field_is_your_turn_too(tmp_path):
    secret = SimpleNamespace(role="AXSecureTextField", title="Password", secure=True)
    agent, brain, said, logged, commands, turns = agent_for(tmp_path, Grabbed(then_focused=secret))
    resume_when(agent, lambda: ("yours", 0) in turns)
    assert agent.run("click twice") == "done"
    assert any("password field is focused" in line for line in logged) and ("counting", 3) not in turns
    assert commands == []  # his app is in front already


def test_moving_during_the_countdown_cancels_it(tmp_path):
    hands = Grabbed()
    agent, brain, said, logged, _, turns = agent_for(tmp_path, hands)

    def nudge():  # move once, as soon as the countdown starts
        while ("counting", 3) not in turns:
            time.sleep(0.002)
        hands._pos = (950, 950)
    threading.Thread(target=nudge, daemon=True).start()
    assert agent.run("click twice") == "done"
    counts = [n for k, n in turns if k == "counting"]
    assert counts.count(3) >= 2  # it started again after you moved


def test_saying_wait_pauses_him_until_carry_on(tmp_path):
    hands = RecordingHands((10, 10))
    hands.front = "Notes"
    agent, brain, said, logged, commands, turns = agent_for(tmp_path, hands)

    class Waits:
        name = "chatgpt"
        calls = []

        def step(self, *a, **k):
            self.calls.append(1)
            if len(self.calls) == 1:
                agent.pause_by()  # "ruko", while he thinks
                return step("", [act("click", 1, 1)])
            return step("Done.", status="done")
    agent.provider = Waits()
    resume_when(agent, lambda: ("yours", 0) in turns)
    assert agent.run("click it") == "done"
    assert said[0].startswith("Okay, I'll wait.") and ("counting", 3) not in turns  # no countdown: you said wait
    assert agent.hands.calls == []  # the step he planned while you said wait was dropped


def test_stop_while_its_your_turn_ends_the_task(tmp_path):
    agent, brain, said, logged, _, turns = agent_for(tmp_path, Grabbed(then_front="Mail"))

    def stop():
        while ("yours", 0) not in turns:
            time.sleep(0.002)
        agent.stop_by("you pressed Stop")
    threading.Thread(target=stop, daemon=True).start()
    assert agent.run("click twice") == "stopped"


@pytest.mark.parametrize("text,pause,carry,stop", [
    ("wait", True, False, True), ("hold on", True, False, True), ("ruko", True, False, True),
    ("थांबा", True, False, True), ("ek minute", True, False, False), ("बस, रुको", False, False, True),
    ("stop", False, False, True), ("carry on", False, True, False), ("aage karo", False, True, False),
    ("पुढे कर", False, True, False), ("continue", False, True, False), ("done", False, True, False),
    ("open Safari", False, False, False),
])
def test_wait_carry_on_and_stop_words(text, pause, carry, stop):
    assert (is_pause(text), is_carry_on(text), is_stop(text)) == (pause, carry, stop)
