"""Guide mode: numbered steps with arrows that follow your clicks, then the next steps after a fresh look."""

import io
import threading

import pytest
from test_agent import PointRecorder, act, make, step
from test_app import FakeView
from test_typing import WorkingAssistant, until

from skipper.app.controller import Controller
from skipper.config import Config
from skipper.screen.agent import build_system
from skipper.screen.guide import GuideStep, Progress, arrow, badge_corner, label_left, parse
from skipper.screen.overlay import Guide

# ---- following your clicks ---------------------------------------------------------------------------

STEPS = [GuideStep(100, 100, "Click File", 1), GuideStep(300, 400, "Choose Export…", 2),
         GuideStep(900, 400, "Save as PDF", 3)]


def test_a_click_on_the_step_follows_it():
    p = Progress(STEPS)
    assert p.click(500, 500) == []  # somewhere else
    assert p.click(110, 92) == [1]
    assert p.click(110, 92) == []  # step 1 again: already followed
    assert p.click(320, 380) == [2] and not p.finished
    assert p.click(900, 400) == [3] and p.finished


def test_a_click_on_a_later_step_counts_the_ones_before():
    p = Progress(STEPS)
    assert p.click(905, 395) == [1, 2, 3] and p.finished


def test_numbers_carry_on_from_the_last_look():
    p = Progress([GuideStep(10, 10, "", 4), GuideStep(200, 10, "", 5)])
    assert p.click(200, 12) == [4, 5]


def test_the_steps_come_in_as_one_line():
    steps, timeout, area = parse('{"steps": [{"x": 10, "y": 20, "label": "फ़ाइल", "n": 3}], "timeout": 30}')
    assert steps == [GuideStep(10.0, 20.0, "फ़ाइल", 3)] and timeout == 30.0 and area is None
    assert parse('{"steps": [{"x": 1, "y": 2}]}')[0][0].n == 1


def test_steps_on_another_display_are_drawn_over_that_display():
    # a second display to the left of the main one, a little higher
    steps, _, area = parse('{"steps": [{"x": -1700, "y": -80, "label": "A"}], "area": [-1920, -120, 1920, 1080]}')
    assert area == (-1920.0, -120.0, 1920.0, 1080.0)
    assert (steps[0].x, steps[0].y) == (220.0, 40.0)  # from that display's top left


def test_the_instruction_moves_left_only_when_the_right_has_no_room():
    assert not label_left(200, 150, 1440)
    assert label_left(1380, 150, 1440)
    assert not label_left(100, 2000, 1440)  # no room either side: right, and clamped


def test_arrows_run_from_ring_to_ring():
    start, control, end = arrow(GuideStep(100, 100), GuideStep(500, 100))
    assert start == (134, 100) and end == (462, 100)
    assert control[0] == 298 and control[1] > 100  # it bends
    assert arrow(GuideStep(100, 100), GuideStep(140, 100)) is None  # rings touching: no arrow


def test_the_number_keeps_out_of_the_arrows_way():
    steps = [GuideStep(100, 100), GuideStep(400, 400), GuideStep(700, 300)]
    assert badge_corner(steps, 0) == (-0.72, -0.72)  # top left: the arrow leaves to the bottom right
    assert badge_corner(steps, 1) != (-0.72, -0.72)  # the arrow arrives from the top left
    assert badge_corner([GuideStep(1, 1)], 0) == (-0.72, -0.72)


# ---- the overlay process, as SKIPPER sees it ---------------------------------------------------------------

class FakeProc:
    def __init__(self, lines):
        self.stdout = iter([line + "\n" for line in lines])
        self.stdin = io.StringIO()
        self.ended = False

    def poll(self):
        return 0 if self.ended else None

    def terminate(self):
        self.ended = True


def test_the_guide_reports_each_step_you_follow():
    g = Guide(FakeProc(["clicked 1", "clicked 2", "done"]), 2)
    assert g.wait(threading.Event()) == "done" and g.followed == 2


def test_the_guide_can_time_out_or_vanish():
    g = Guide(FakeProc(["clicked 4", "timeout"]), 3)
    assert g.wait(threading.Event()) == "timeout" and g.followed == 4
    assert Guide(FakeProc([]), 1).wait(threading.Event()) == "gone"


class Waiting(FakeProc):
    """Steps on screen that you haven't clicked yet."""

    def __init__(self):
        super().__init__([])
        never = threading.Event()
        self.stdout = iter(never.wait, True)  # no line, ever


def test_stopping_her_or_typing_to_her_takes_the_steps_away():
    stop = threading.Event()
    stop.set()
    proc = Waiting()
    assert Guide(proc, 2).wait(stop) == "stopped" and proc.ended
    proc = Waiting()
    assert Guide(proc, 2).wait(threading.Event(), lambda: True) == "told" and proc.ended


# ---- the agent -------------------------------------------------------------------------------------------

class GuideRecorder:
    """The overlay, with steps that you follow as `plan` says: how many you click on each look, or the
    word the guide ends with."""

    def __init__(self, plan):
        self.plan = list(plan)
        self.points, self.shown = [], []

    def point(self, x, y, label=""):
        self.points.append((x, y, label))

    def flash(self, x, y):
        pass

    def clear(self):
        pass

    def guide(self, steps, first=1, timeout=120.0, area=None, halos=None):
        self.shown.append((first, [label for _, _, label in steps], steps))
        self.areas = [*getattr(self, "areas", []), area]
        follow = self.plan.pop(0) if self.plan else len(steps)
        return FakeGuide(first, len(steps), follow)


class FakeGuide:
    def __init__(self, first, count, follow):
        self.first, self.count, self.follow = first, count, follow
        self.followed = 0
        self.closed = False

    def wait(self, stop, interrupted=lambda: False):
        if self.follow in {"stopped", "told"}:
            if self.follow == "stopped":
                stop.set()
            return self.follow
        self.followed = self.first + self.follow - 1 if self.follow else 0
        return "done" if self.follow == self.count else "timeout"

    def close(self):
        self.closed = True


def guide(tmp_path, steps, plan=()):
    agent, brain, said, logged, *_ = make(tmp_path, steps, control="guide")
    agent.overlay = GuideRecorder(plan)
    return agent, brain, said, logged


def test_she_shows_numbered_steps_and_waits_while_you_follow_them(tmp_path):
    agent, brain, said, logged = guide(tmp_path, [
        step("Here's how.", [act("point", 30, 10, "Click File"), act("point", 60, 120, "Choose Export…")], "continue"),
        step("Last one.", [act("point", 600, 400, "Save as PDF")], "done"),
    ])
    assert agent.run("how do I save this as a PDF?") == "done"
    first, second = agent.overlay.shown
    assert first[:2] == (1, ["Click File", "Choose Export…"])
    assert second[:2] == (3, ["Save as PDF"])  # numbers carry on, and the last single step waits too
    x, y, _ = first[2][0]
    assert abs(x - 35.2) < 1 and abs(y - 11.7) < 1  # in screen points
    assert agent.hands.calls == []  # he never clicks
    assert said == ["Here's how.", "Last one.", "That's it, you did it."]
    later = brain.calls[1]["prompt"]
    assert 'showed steps 1. "Click File"; 2. "Choose Export…"; the user clicked each one' in later
    assert "step 1: Click File" in logged


def test_if_you_dont_follow_she_stops_showing(tmp_path):
    agent, brain, said, _ = guide(tmp_path, [
        step("Two steps.", [act("point", 30, 10, "Click File"), act("point", 60, 120, "Export")], "continue"),
    ], plan=[1])
    assert agent.run("export it") == "timeout"
    assert said[-1] == "I'll stop showing you here. Ask me again when you're ready." and len(brain.calls) == 1


def test_one_point_and_done_is_just_showing_where(tmp_path):
    agent, brain, said, _ = guide(tmp_path, [step("It's here.", [act("point", 614, 384, "Dark mode")], "done")])
    assert agent.run("where is dark mode?") == "done"
    assert agent.overlay.shown == [] and agent.overlay.points[0][2] == "Dark mode"


def test_stop_ends_the_walk_through(tmp_path):
    agent, brain, said, _ = guide(tmp_path, [
        step("Two steps.", [act("point", 30, 10, "A"), act("point", 60, 120, "B")], "continue"),
    ], plan=["stopped"])
    assert agent.run("show me") == "stopped" and len(brain.calls) == 1


def test_typing_to_her_mid_walk_through_gets_a_fresh_look(tmp_path):
    agent, brain, said, _ = guide(tmp_path, [
        step("Two steps.", [act("point", 30, 10, "A"), act("point", 60, 120, "B")], "continue"),
        step("Another way.", [act("point", 90, 90, "C")], "done"),
    ], plan=["told", 1])
    plain = agent.overlay.guide

    def guide_and_type(*a, **kw):
        g = plain(*a, **kw)
        if len(agent.overlay.shown) == 1:
            agent.tell("I don't have a File menu")
        return g

    agent.overlay.guide = guide_and_type
    assert agent.run("show me") == "done"
    assert "I don't have a File menu" in brain.calls[1]["prompt"]
    assert "the user followed 0 of them, then typed to you" in brain.calls[1]["prompt"]
    assert agent.overlay.shown[1][0] == 1  # nothing was followed: numbering starts again


def test_without_an_overlay_that_follows_clicks_she_just_points(tmp_path):
    agent, brain, said, _ = guide(tmp_path, [
        step("Two steps.", [act("point", 30, 10, "A"), act("point", 60, 120, "B")], "continue"),
    ])
    agent.overlay = PointRecorder()  # points only: it can't show steps
    assert agent.run("show me") == "done"
    assert [p[2] for p in agent.overlay.points] == ["A", "B"]


def test_the_model_is_told_about_numbered_steps():
    system = build_system(Config(), "guide")
    assert "numbered" in system and "at most 5" in system and "status continue" in system


@pytest.mark.parametrize("task,said", [
    ("PDF कैसे सेव करें, दिखाओ", "बस, हो गया। आपने कर लिया।"),
    ("PDF कसा सेव करायचा ते दाखव", "झालं, तुम्ही केलंत."),
])
def test_she_says_its_done_in_your_language(tmp_path, task, said):
    agent, brain, spoken, _ = guide(tmp_path, [
        step("", [act("point", 30, 10, "१"), act("point", 60, 120, "२")], "done"),
    ])
    agent.cfg.reply_language = "same"  # Reply language: same as you speak
    agent.run(task)
    assert spoken[-1] == said


# ---- the panel ------------------------------------------------------------------------------------------

def test_the_panel_says_she_is_showing_you(tmp_path):
    gate = threading.Event()

    class Showing(WorkingAssistant):
        def handle(self, text, language="", opened=""):
            self.screen_mode = "guide"
            return super().handle(text, language, opened)

    made = []
    view = FakeView()
    c = Controller(Config(home=tmp_path), view,
                   make_assistant=lambda cfg, out: made.append(Showing(cfg, out, gate)) or made[-1])
    c.submit("screen show me how")
    until(lambda: c.state == "guiding")
    assert c.submit("I can't see it")
    assert made[0].told == ["I can't see it"]
    gate.set()
    c.wait(2)
    assert "acting" not in view.states and view.states[-1] == "idle"
