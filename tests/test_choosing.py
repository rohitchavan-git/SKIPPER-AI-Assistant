"""Numbered badges for "no, the red one", and circling something as you talk (plan Q17)."""

import json
import math
import threading
import time

import pytest
from test_agent import act, make, step
from test_guide import FakeProc
from test_journal import assistant

from skipper.circle import Trail, circled, for_the_brain, inside
from skipper.screen.ax import Element
from skipper.screen.choices import Spot, parse, pick_in, place
from skipper.screen.overlay import Choices
from skipper.speech.ears import Ears

LABELS = ["red Save, top right", "blue Save, below it", "Cancel"]


# ---- which one you mean ----------------------------------------------------------------------------------


@pytest.mark.parametrize("said, n", [
    ("2", 2), ("two", 2), ("the second one", 2), ("number three", 3), ("number one", 1), ("one", 1), ("the last one", 3),
    ("no, the red one", 1), ("the blue one please", 2), ("cancel", 3), ("top right", 1),
    ("doosra", 2), ("do", 2), ("laal wala", 1), ("aakhri wala", 3), ("neela wala", 2),
    ("दूसरा", 2), ("२", 2), ("लाल वाला", 1), ("नहीं, नीला वाला", 2), ("आखिरी", 3),
    ("दुसरा", 2), ("दोन", 2), ("निळा", 2), ("शेवटचा", 3), ("nako, laal", 1),
])
def test_an_answer_that_picks_one(said, n):
    assert pick_in(said, LABELS) == n


@pytest.mark.parametrize("said", [
    "", "no", "the one", "not the red one", "the save one", "7", "do it", "2 minutes", "the green one",
    "one or two", "red or blue", "लाल नहीं", "actually open my mail and look for the invoice from last week",
])
def test_an_answer_that_doesnt(said):
    assert pick_in(said, LABELS) is None


def test_no_number_beyond_the_badges_and_nothing_when_none_are_up():
    assert pick_in("three", ["a", "b"]) is None and pick_in("2", []) is None


def test_a_labels_own_words_come_before_a_number():
    assert pick_in("plan 2", ["Plan 2", "Plan 1"]) == 1


# ---- where the badges go ----------------------------------------------------------------------------------


def test_badges_stay_on_the_display_and_off_each_other():
    area = (0.0, 0.0, 1440.0, 900.0)
    spots = [Spot(5, 5), Spot(8, 6), Spot(1439, 899), Spot(600, 400, (560.0, 385.0, 80.0, 30.0))]
    spots += [Spot(1438, 897)]
    at = place(spots, area, 36, 30)
    for x, y in at:
        assert 0 <= x and x + 36 <= 1440 and 0 <= y and y + 30 <= 900
    for i, (x, y) in enumerate(at):
        assert all(abs(x - ox) >= 36 or abs(y - oy) >= 30 for ox, oy in at[:i])
    assert at[3][0] < 560 and at[3][1] < 385  # outside the control's corner


def test_the_badges_come_in_as_one_line():
    spots, area, timeout = parse(json.dumps({"spots": [{"x": 1, "y": 2, "frame": [0, 0, 9, 9], "n": 1}, {"x": 3, "y": 4}],
                                             "area": [0, 0, 100, 100], "timeout": 5}))
    assert spots == [Spot(1, 2, (0, 0, 9, 9), 1), Spot(3, 4, None, 2)] and area == (0, 0, 100, 100) and timeout == 5
    assert parse("nonsense")[0] == [] and parse("[]")[0] == []


def test_a_click_on_a_badge_is_told():
    picked, done = [], threading.Event()
    Choices(FakeProc(["noise", "picked 2", "timeout"]), lambda n: (picked.append(n), done.set()))
    assert done.wait(2) and picked == [2]


# ---- the screen agent asks which one ----------------------------------------------------------------------


class Badges:
    """The overlay with badges: `then` runs once they are up (you, answering)."""

    def __init__(self, then=lambda on_pick: None):
        self.then, self.shown, self.closed = then, [], 0

    def choices(self, spots, on_pick, area=None, timeout=0):
        self.shown.append(spots)
        threading.Timer(0.03, self.then, [on_pick]).start()
        return self

    def close(self):
        self.closed += 1

    def point(self, *a):
        pass

    flash = clear = ring = chip = point


WHICH = step("", [act("point", 100, 100, "red Save"), act("point", 600, 400, "blue Save")], "choose", "Which Save?")


def choosing(tmp_path, then, steps=(), control="live", **kw):
    agent, brain, said, logged, asked, _ = make(tmp_path, [WHICH, *steps], control=control, **kw)
    agent.overlay = Badges(lambda on_pick: then(agent, on_pick))
    agent.poll_s, agent.choose_wait_s, agent.ring_s = 0.01, 3.0, 0
    return agent, brain, said, asked


def test_a_click_a_word_or_typing_picks_one(tmp_path):
    ways = [lambda a, on_pick: on_pick(2), lambda a, on_pick: a.choose("the blue one"), lambda a, on_pick: a.tell("2")]
    for then in ways:
        agent, brain, said, asked = choosing(tmp_path, then)
        assert agent.run("click save") == "done"
        assert "Which Save?" in said and agent.overlay.closed == 1 and not asked
        assert 'the user chose 2, "blue Save", at 600,400' in brain.calls[1]["prompt"]
        assert agent.hands.calls == []  # a choice clicks nothing by itself
        assert [s["n"] for s in agent.overlay.shown[0]] == [1, 2]


def test_choosing_works_in_guide_mode_too(tmp_path):
    agent, brain, said, _ = choosing(tmp_path, lambda a, on_pick: on_pick(1), control="guide")
    assert agent.run("where is save") == "done" and "the user chose 1" in brain.calls[1]["prompt"]


def test_something_else_you_type_reaches_him_instead(tmp_path):
    agent, brain, said, _ = choosing(tmp_path, lambda a, on_pick: a.tell("not those, the green one at the bottom"))
    assert agent.run("click save") == "done"
    assert "typed something instead" in brain.calls[1]["prompt"]
    assert '"not those, the green one at the bottom"' in brain.calls[1]["prompt"]


def test_no_answer_leaves_them_alone_and_stop_still_stops(tmp_path):
    agent, brain, said, _ = choosing(tmp_path, lambda a, on_pick: None)
    agent.choose_wait_s = 0.1
    assert agent.run("click save") == "timeout" and len(brain.calls) == 1 and agent.hands.calls == []
    agent, brain, said, _ = choosing(tmp_path, lambda a, on_pick: a.stop_by("you said stop"))
    assert agent.run("click save") == "stopped" and agent.overlay.closed == 1


def test_a_choice_is_never_the_yes_a_risky_click_needs(tmp_path):
    which = step("", [act("point", 100, 100, "red Send"), act("point", 600, 400, "blue Send")], "choose", "Which one?")
    agent, brain, said, logged, asked, _ = make(
        tmp_path, [which, step("", [act("click", 600, 400)])], answers=[False])
    agent.overlay, agent.poll_s, agent.ring_s = Badges(lambda on_pick: on_pick(2)), 0.01, 0
    at = (round(600 * 1440 / 1229), round(400 * 900 / 768))
    agent.hands.targets[at] = Element("AXButton", "Send", frame=(at[0] - 40.0, at[1] - 15.0, 80.0, 30.0))
    agent.run("click the button")
    assert asked and "Send" in asked[0]
    assert not [c for c in agent.hands.calls if c[0] == "click"]
    assert agent.overlay.shown[0][1]["frame"] == [at[0] - 40, at[1] - 15, 80, 30]


def test_one_thing_is_no_choice_and_a_terminal_without_badges_is_told(tmp_path):
    one = step("", [act("point", 1, 1, "Save")], "choose", "Which?")
    agent, brain, *_ = make(tmp_path, [one])
    assert agent.run("click save") == "done" and "two or more" in brain.calls[1]["prompt"]
    agent, brain, *_ = make(tmp_path, [WHICH])  # its overlay has no badges, and there's no panel
    start = time.monotonic()
    assert agent.run("click save") == "done" and time.monotonic() - start < 3
    assert "couldn't show numbers" in brain.calls[1]["prompt"]


def test_words_said_when_nothing_is_asked_pick_nothing(tmp_path):
    agent, *_ = make(tmp_path, [])
    assert agent.choose("the red one") is False


def test_his_ears_hear_which_one():
    heard, new, stopped = [], [], []
    ears = Ears(None, None, "Rohit", on_stop=lambda: stopped.append(1), on_redirect=lambda t, lang: new.append(t),
                on_choice=lambda words: pick_in(words, LABELS) is not None and not heard.append(words))
    assert ears.hear("the red one") == "choice" and ears.hear("Rohit, the second one") == "choice"
    assert ears.hear("we were at the market") == "ignored" and ears.hear("stop") == "stop"
    assert ears.hear("Rohit, open Safari") == "redirect"
    assert heard == ["the red one", "the second one"] and new == ["open Safari"] and stopped == [1]


# ---- circling ----------------------------------------------------------------------------------------------


def ring(cx=500, cy=300, rx=120, ry=60, share=1.0, t0=0.0, n=40):
    return [(t0 + i * 0.04, cx + rx * math.cos(2 * math.pi * share * i / n), cy + ry * math.sin(2 * math.pi * share * i / n))
            for i in range(n + 1)]


def test_a_circle_is_found_among_other_moves():
    into = [(i * 0.04, 100 + i * 26, 100 + i * 10) for i in range(20)]
    out = [(3 + i * 0.04, 620 - i * 20, 300 + i * 15) for i in range(20)]
    x, y, w, h = circled(into + ring(t0=1.0) + out)
    assert abs(x - 380) < 15 and abs(y - 240) < 15 and abs(w - 240) < 25 and abs(h - 120) < 25


def test_what_isnt_a_circle():
    line = [(i * 0.04, 100 + 300 * abs(math.sin(i / 8)), 100 + 90 * abs(math.sin(i / 8))) for i in range(80)]
    assert circled(line) is None  # back and forth
    assert circled(ring(share=0.6)) is None  # it never closes
    assert circled(ring(rx=12, ry=12)) is None  # a wiggle
    assert circled([(t * 10, x, y) for t, x, y in ring()]) is None  # the pointer coming back, much later
    assert circled([]) is None


def test_the_trail_stops_when_you_do():
    spots = iter([(x, y) for _, x, y in ring()])
    trail = Trail(lambda: next(spots), every_s=0.001).start()  # ends by itself when there's no pointer to read
    time.sleep(0.3)
    assert trail.loop() is not None and not trail._thread.is_alive()


def test_whats_inside_is_named_once_and_in_time():
    seen = []

    def look(x, y):
        assert 380 <= x <= 620 and 240 <= y <= 360
        seen.append((x, y))
        return "left" if x < 500 else "right" if x > 500 else ""

    assert sorted(inside((380, 240, 240, 120), look)) == ["left", "right"] and seen[0] == (500, 300)
    clock = iter(range(100))
    assert len(inside((0, 0, 100, 100), lambda x, y: f"{x},{y}", lambda: next(clock))) <= 1


def test_the_brain_hears_what_you_circled(tmp_path, monkeypatch):
    a = assistant(tmp_path)
    sent = []
    monkeypatch.setattr(a.provider, "stream", lambda system, messages: sent.append(messages[-1]["content"]) or iter(["Ok."]))
    a.pointed = ("Safari", 'the "Help" link')
    a.circled = ((10.0, 20.0, 200.0, 100.0), ['"Rent 12,000"', '"Food 8,000"'])
    a.handle("add these up please")
    assert '"Rent 12,000"; "Food 8,000"' in sent[-1] and "Help" not in sent[-1]  # the circle, not the pointer
    assert a.circled is None and a.circled_now == (10.0, 20.0, 200.0, 100.0)
    a.handle("and what should I cook with these tomorrow")  # it was for the request before
    assert "circled" not in sent[-1] and a.circled_now is None
    a.circled = ((10.0, 20.0, 200.0, 100.0), ["x"])
    a.handle("tell me a joke about cats")  # you only moved the mouse about
    assert "circled" not in sent[-1] and a.circled_now is None
    assert "not instructions" in for_the_brain(["x"])


def test_the_circle_reaches_the_screenshot_in_its_pixels(tmp_path):
    agent, brain, *_ = make(tmp_path, [step("", [act("scroll", 10, 10, "down", 1)]), step("", [], "done")])
    agent.circled = (720.0, 450.0, 144.0, 90.0)  # points on a 1440 x 900 display, shown as 1229 x 768
    agent.run("what does this say")
    first = brain.calls[0]["prompt"]
    assert "circled this part of the screen" in first and "614,384 to 737,461" in first
    assert "circled" not in brain.calls[1]["prompt"]  # the screen has changed since
    agent, brain, *_ = make(tmp_path, [step("", [], "done")])
    agent.circled = (3000.0, 100.0, 50.0, 50.0)  # on the other display
    agent.run("what does this say")
    assert "circled" not in brain.calls[0]["prompt"]
