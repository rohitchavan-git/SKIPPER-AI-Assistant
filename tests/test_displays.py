"""Several displays: he looks at the one you're using, can look at another, and aims on the one he saw."""

import threading

from skipper.screen.capture import FakeScreen, Shot
from skipper.screen.displays import Display, describe, pick

from skipper.screen.agent import parse_step

from test_agent import act, make, step

MAIN = Display(1, 0, 0, 1440, 900)
LEFT = Display(2, -1920, -120, 1920, 1080)  # a bigger display to the left, a little higher
ABOVE = Display(3, 0, -1080, 1920, 1080)


def test_she_looks_at_the_display_the_front_window_is_on():
    every = [MAIN, LEFT, ABOVE]
    assert pick(every, window=(-1500, 100, 800, 600)) == LEFT
    assert pick(every, window=(1200, 200, 800, 600), pointer=(-50, 10)) == MAIN  # most of it is on the main one
    assert pick(every, window=(100, -900, 400, 300)) == ABOVE


def test_without_a_window_she_looks_where_your_pointer_is():
    every = [MAIN, LEFT]
    assert pick(every, pointer=(-10, 400)) == LEFT
    assert pick(every, window=(5000, 5000, 10, 10), pointer=(30, 30)) == MAIN  # a window on no display
    assert pick(every, pointer=(-1930, 0)) == LEFT  # just off the edge: the nearest
    assert pick(every) == MAIN


def test_the_display_she_asks_for_wins():
    assert pick([MAIN, LEFT], window=(10, 10, 300, 300), number=2) == LEFT
    assert pick([MAIN, LEFT], number=7, pointer=(-10, 10)) == LEFT  # no display 7: as usual


def test_points_on_another_display_land_on_that_display():
    shot = Shot(b"", "image/jpeg", 1365, 768, 1920, 1080, left=-1920, top=-120, display=2, displays=2)
    assert shot.to_screen(0, 0) == (-1920.0, -120.0)
    assert shot.to_screen(1365 / 2, 768 / 2) == (-960.0, 420.0)
    assert shot.to_image(-960.0, 420.0) == (682, 384)
    assert shot.area == (-1920, -120, 1920, 1080)


def test_a_fake_screen_can_be_two_displays():
    screen = FakeScreen(displays=[MAIN, LEFT], using=2)
    shot = screen.grab()
    assert (shot.display, shot.displays, shot.left, shot.top) == (2, 2, -1920, -120)
    screen.pin(1)
    assert screen.grab().display == 1 and screen.grab().chosen


def test_the_model_is_told_which_display_it_sees(tmp_path):
    agent, brain, said, logged, *_ = make(tmp_path, [step("Done.", [], "done")], control="live")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=2)
    agent.run("close the window on my other screen")
    prompt = brain.calls[0]["prompt"]
    assert "The user has 2 displays; this screenshot is display 2 (the one the user is working on)" in prompt
    assert "display: amount = a display number" in brain.calls[0]["system"]


def test_one_display_says_nothing_about_displays(tmp_path):
    agent, brain, *_ = make(tmp_path, [step("Done.", [], "done")], control="live")
    agent.run("hi")
    assert "displays" not in brain.calls[0]["prompt"]


def test_she_can_look_at_another_display_then_click_there(tmp_path):
    agent, brain, said, logged, *_ = make(tmp_path, [
        step("Looking at your other display.", [act("display", amount=1)], "continue"),
        step("", [act("click", 100, 100)], "done"),
    ], control="live")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=2)
    assert agent.run("click the thing on my laptop screen") == "done"
    assert "display 1 (the one you asked to see)" in brain.calls[1]["prompt"]
    assert "looked at display 1" in brain.calls[1]["prompt"]
    (_, x, y, *_), = [c for c in agent.hands.calls if c[0] == "click"]
    assert (x, y) == agent.screen.grab().to_screen(100, 100) and x > 0  # on the main display, not the left one


def test_a_click_on_the_left_display_has_a_negative_x(tmp_path):
    agent, brain, *_ = make(tmp_path, [step("", [act("click", 100, 100)], "done")], control="live")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=2)
    agent.run("click it")
    (_, x, y, *_), = [c for c in agent.hands.calls if c[0] == "click"]
    assert x < 0


def test_there_is_no_display_3_when_you_have_two():
    shot = Shot(b"", "image/jpeg", 1229, 768, 1440, 900, displays=2)
    s = parse_step({"say": "", "status": "continue", "actions": [
        {"do": "display", "x": None, "y": None, "to_x": None, "to_y": None, "text": None, "amount": 3}]}, shot)
    assert s.actions == [] and "no display 3" in s.problems[0]


def test_opening_an_app_looks_where_it_opened(tmp_path):
    agent, brain, *_ = make(tmp_path, [
        step("", [act("display", amount=2)], "continue"),
        step("", [act("open_app", text="Notes")], "continue"),
        step("Done.", [], "done"),
    ], control="live")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=1)
    agent.run("open notes")
    assert "display 2 (the one you asked to see)" in brain.calls[1]["prompt"]
    assert "display 1 (the one the user is working on)" in brain.calls[2]["prompt"]


def test_guide_steps_go_on_the_display_she_saw(tmp_path):
    from test_guide import GuideRecorder

    agent, brain, *_ = make(tmp_path, [
        step("Here.", [act("point", 30, 10, "Click File"), act("point", 60, 120, "Export")], "done"),
    ], control="guide")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=2)
    agent.overlay = GuideRecorder(())
    agent.run("how do I export?")
    assert agent.overlay.areas == [(-1920, -120, 1920, 1080)]
    (x, y, _), _ = agent.overlay.shown[0][2]
    assert x < 0


def test_in_guide_mode_she_may_look_at_another_display_first(tmp_path):
    agent, brain, *_ = make(tmp_path, [
        step("", [act("display", amount=2)], "continue"),
        step("It's here.", [act("point", 30, 10, "Wi-Fi")], "done"),
    ], control="guide")
    agent.screen = FakeScreen(displays=[MAIN, LEFT], using=1)
    assert agent.run("where is the Wi-Fi menu") == "done"
    assert len(brain.calls) == 2
    x, y, label = agent.overlay.points[0]
    assert x < 0 and label == "Wi-Fi"


def test_describe():
    assert describe(LEFT, 2) == "This is display 2 of 2 (the one with the app in front, or the pointer)."


def test_captions_go_to_the_display_you_are_on():
    import os

    from skipper.screen.caption import BOTTOM_PT, serve

    class Panel:
        screen_w, screen_h = 1440.0, 900.0

        def __init__(self):
            self.shown, self.t = [], 0.0

        def show(self, png, left, top, w, h):
            self.shown.append((left, top, w, h))

        def hide(self):
            pass

        def pump(self, s):
            self.t += s

    r, w = os.pipe()
    os.write(w, b'{"text": "Hello"}\n')
    os.close(w)
    panel = Panel()
    t = threading.Thread(target=serve, args=(panel, r), kwargs={"clock": lambda: panel.t, "where": lambda: LEFT})
    t.start()
    t.join(5)
    left, top, wd, h = panel.shown[0]
    assert -1920 < left < 0 and abs(left - (-1920 + (1920 - wd) / 2)) < 0.01
    assert top == -120 + 1080 - BOTTOM_PT - h
