import json

import pytest

from skipper.config import Config
from skipper.providers.base import ProviderError
from skipper.screen.agent import (
    STEP_SCHEMA,
    BadStep,
    ScreenAgent,
    build_prompt,
    build_system,
    control_mode,
    parse_step,
    same_app,
)
from skipper.screen.capture import FakeScreen, Shot
from skipper.screen.hands import RecordingHands

SHOT = Shot(b"", "image/jpeg", 1229, 768, 1440, 900)


def act(do, x=None, y=None, text=None, amount=None, to_x=None, to_y=None):
    return {"do": do, "x": x, "y": y, "to_x": to_x, "to_y": to_y, "text": text, "amount": amount}


def step(say="", actions=(), status="continue", question=None):
    return {"say": say, "actions": list(actions), "status": status, "question": question}


class ScriptedBrain:
    name = "chatgpt"

    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def step(self, system, prompt, image, mime, schema):
        self.calls.append({"system": system, "prompt": prompt, "image": image, "mime": mime, "schema": schema})
        if not self.steps:
            return step("All done.", status="done")
        nxt = self.steps.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        return nxt


class PointRecorder:
    def __init__(self):
        self.points = []

    def point(self, x, y, label=""):
        self.points.append((x, y, label))

    def flash(self, x, y):
        self.points.append((x, y, "flash"))

    def clear(self):
        pass


def make(tmp_path, steps, control="live", answers=(), consent=True, dry_run=False, hands=None, **kw):
    cfg = Config(home=tmp_path, control=control, dry_run=dry_run)
    if consent:
        (tmp_path / "consent.json").write_text(json.dumps({"chatgpt": True}))
    said, logged, asked, commands = [], [], [], []
    replies = list(answers)

    def confirm(q):
        asked.append(q)
        return replies.pop(0) if replies else False

    def run_command(line):
        commands.append(line)
        return None

    brain = ScriptedBrain(steps)
    kw.setdefault("key_settle_s", 0)
    agent = ScreenAgent(cfg, brain, FakeScreen(1440, 900), hands or RecordingHands((10, 10)), said.append,
                        logged.append, confirm, run_command, overlay=PointRecorder(),
                        consent_path=tmp_path / "consent.json", settle_s=0, **kw)
    return agent, brain, said, logged, asked, commands


# ---- parsing ----------------------------------------------------------------


def test_parse_step_keeps_good_actions_and_reports_bad_ones():
    s = parse_step(step("Opening it.", [act("click", 600, 400), act("click", 5000, 10), act("fly"),
                                        act("type", text="milk")]), SHOT)
    assert [a.do for a in s.actions] == ["click", "type"]
    assert len(s.problems) == 2 and "outside" in s.problems[0]


def test_parse_step_clamps_scroll_and_wait_and_defaults_the_question():
    s = parse_step(step(actions=[act("scroll", 10, 10, "DOWN", 500), act("wait", amount=60)], status="ask"), SHOT)
    assert s.actions[0].text == "down" and s.actions[0].amount == 30
    assert s.actions[1].amount == 5.0
    assert s.question == "Should I go ahead?"


@pytest.mark.parametrize("bad", [[], {"status": "dance"}, {"status": "done", "actions": "click"}])
def test_parse_step_rejects_what_it_cant_use(bad):
    with pytest.raises(BadStep):
        parse_step(bad, SHOT)


def test_parse_step_caps_actions_per_step():
    s = parse_step(step(actions=[act("wait", amount=0.1)] * 12), SHOT)
    assert len(s.actions) == 8 and "first 8" in s.problems[-1]


def test_schema_is_strict_everywhere():
    def check(node):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
            for child in node["properties"].values():
                check(child)
        if node.get("type") == "array":
            check(node["items"])
    check(STEP_SCHEMA)


def test_prompts_name_the_mode_size_and_history():
    cfg = Config(name="Skipper", title="Boss")
    assert "GUIDE MODE" in build_system(cfg, "guide")
    assert "LOOK MODE" in build_system(cfg, "look")
    assert "Always answer in Hindi" in build_system(cfg, "live", "Always answer in Hindi")
    prompt = build_prompt("open Notes", 2, ["clicked Notes"], SHOT, 20)
    assert "1229x768" in prompt and "1. clicked Notes" in prompt and "Step 2 of at most 20" in prompt


def test_control_mode():
    assert control_mode(Config(control="off"), look=True) == "off"
    assert control_mode(Config(control="guide"), look=True) == "look"
    assert control_mode(Config(control="live", dry_run=True)) == "dry-run"
    assert control_mode(Config(control="sideways")) == "guide"


# ---- the loop ---------------------------------------------------------------


def test_live_task_clicks_types_and_finishes(tmp_path):
    agent, brain, said, logged, asked, commands = make(tmp_path, [
        step("Opening Notes.", [act("open_app", text="Notes")]),
        step("Writing it down.", [act("click", 614, 384), act("type", text="Milk\nEggs"), act("keys", text="cmd+s")]),
        step("Done, Boss.", status="done"),
    ])
    assert agent.run("write a shopping list in Notes") == "done"
    assert commands == ["open_app Notes"]
    calls = agent.hands.calls
    assert calls[0][0] == "click" and abs(calls[0][1] - 720) < 1 and abs(calls[0][2] - 450) < 1
    assert calls[1:] == [("type", "Milk\nEggs"), ("keys", "cmd+s")]
    assert said == ["Opening Notes.", "Writing it down.", "Done, Boss."]
    assert len(brain.calls) == 3 and brain.calls[0]["mime"] == "image/jpeg"
    assert "open_app Notes" in brain.calls[1]["prompt"]  # history goes back to the model


def test_guide_mode_points_and_never_clicks(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [
        step("It's the switch on the right.", [act("point", 614, 384, "Dark mode"), act("click", 614, 384)], "done"),
    ], control="guide")
    assert agent.run("where is dark mode?") == "done"
    assert agent.hands.calls == []
    (x, y, label), = agent.overlay.points
    assert label == "Dark mode" and abs(x - 720) < 1
    assert "GUIDE MODE" in brain.calls[0]["system"]


def test_look_answers_in_one_step(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [step("That's a build error in Xcode.", status="done")], control="live")
    assert agent.run("what's this error?", look=True) == "done"
    assert said == ["That's a build error in Xcode."] and agent.hands.calls == []


def test_dry_run_prints_the_first_step_only(tmp_path):
    agent, brain, said, logged, asked, commands = make(tmp_path, [
        step("I'd send it.", [act("click", 10, 10)], "ask", "Send the email?"),
    ], dry_run=True)
    assert agent.run("send the email") == "dry run"
    assert agent.hands.calls == [] and asked == [] and commands == []
    assert any("would ask first: Send the email?" in line for line in logged)
    assert any("would click at 10,10" in line for line in logged)


def test_ask_runs_the_actions_only_after_yes(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("Ready to send.", [act("click", 100, 100)], "ask", "Send it?")],
                               answers=[True])
    assert agent.run("send it") == "done"
    assert asked == ["Send it?"] and agent.hands.calls[0][0] == "click"


def test_ask_answered_no_stops_without_acting(tmp_path):
    agent, brain, said, logged, asked, commands = make(
        tmp_path, [step("", [act("click", 100, 100)], "ask", "Delete these 40 files?")], answers=[False])
    assert agent.run("clean up") == "declined"
    assert agent.hands.calls == [] and said[-1] == "Okay, I won't."


def test_risky_keys_need_a_yes_even_when_the_model_doesnt_ask(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("keys", text="cmd+q"), act("keys", text="cmd+t")])],
                               answers=[False])
    assert agent.run("quit it") == "declined"
    assert asked == ["Pressing cmd+q will quit the app. Go ahead?"]
    assert agent.hands.calls == []  # after a no, the rest of that step (which counted on it) isn't done


def test_risky_keys_inside_an_approved_ask_run(tmp_path):
    agent, *_, asked, _ = make(tmp_path, [step("", [act("keys", text="cmd+q")], "ask", "Quit Safari?")],
                               answers=[True])
    agent.run("quit safari")
    assert asked == ["Quit Safari?"] and agent.hands.calls == [("keys", "cmd+q")]


def test_card_numbers_are_never_typed(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [step("", [act("type", text="4111 1111 1111 1111")]),
                                             step("Okay.", status="stop")])
    agent.run("pay for it")
    assert agent.hands.calls == []
    assert "card number" in said[0]
    assert "refused to type" in brain.calls[1]["prompt"]


def test_bad_web_addresses_are_refused_by_the_command_gate(tmp_path):
    agent, brain, *_, commands = make(tmp_path, [step("", [act("open_url", text="javascript:alert(1)")]),
                                                 step("", status="stop")])
    agent.run("open it")
    assert commands == [] and "refused open_url" in brain.calls[1]["prompt"]


def test_unusable_answers_are_retried_then_the_step_limit_ends_it(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [{"status": "nope"}] * 5, max_steps=3)
    assert agent.run("anything") == "step limit"
    assert "unusable" in brain.calls[1]["prompt"]
    assert "3 steps" in said[-1]


def test_a_stop_ends_the_task_before_the_next_action(tmp_path):
    class StoppingHands(RecordingHands):
        def click(self, *a, **k):
            super().click(*a, **k)
            agent.stop.set()

    agent, *_ = make(tmp_path, [step("", [act("click", 1, 1), act("click", 2, 2)]), step("", [act("click", 3, 3)])],
                     hands=StoppingHands())
    assert agent.run("click around") == "stopped"
    assert [c[0] for c in agent.hands.calls] == ["click"]


def test_keyboard_interrupt_stops_cleanly(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [KeyboardInterrupt()])
    assert agent.run("anything") == "stopped" and said == ["Stopped."]


def test_provider_errors_are_spoken(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [ProviderError("ChatGPT isn't signed in for the Codex CLI.")])
    assert agent.run("anything") == "provider error"
    assert "signed in" in said[-1]


def test_off_never_looks(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [], control="off")
    assert agent.run("anything") == "off" and brain.calls == [] and agent.screen.grabs == 0


def test_consent_is_asked_once_and_remembered(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("Hi.", status="done")] * 2, consent=False,
                                                answers=[True])
    agent.run("look", look=True)
    agent.run("look again", look=True)
    assert len(asked) == 1 and "ChatGPT" in asked[0]
    assert json.loads((tmp_path / "consent.json").read_text()) == {"chatgpt": True}


def test_no_consent_no_screenshot(tmp_path):
    agent, brain, said, *_ = make(tmp_path, [], consent=False, answers=[False])
    assert agent.run("look", look=True) == "no consent"
    assert agent.screen.grabs == 0 and brain.calls == []


def test_missing_permissions_are_explained(tmp_path):
    class NoHands(RecordingHands):
        def ready(self):
            return "I need Accessibility permission to click and type."

    agent, brain, said, *_ = make(tmp_path, [], hands=NoHands())
    assert agent.run("click it") == "no hands" and "Accessibility" in said[0]


# ---- you moving the mouse ---------------------------------------------------


class MovingBrain(ScriptedBrain):
    """Moves the pointer while 'thinking', on the calls listed in move_on."""

    def __init__(self, steps, hands, move_on):
        super().__init__(steps)
        self.hands, self.move_on = hands, set(move_on)

    def step(self, *a, **k):
        if len(self.calls) + 1 in self.move_on:
            x, y = self.hands._pos
            self.hands._pos = (x + 200, y)
        return super().step(*a, **k)


def live_agent(tmp_path, steps, move_on):
    from skipper.screen.watch import Watchdog

    hands = RecordingHands((10, 10))
    agent, brain, said, logged, *_ = make(tmp_path, [], hands=hands,
                                          watchdog_factory=lambda stop, h: Watchdog(stop, h, interval=0.005))
    agent.provider = MovingBrain(steps, hands, move_on)
    return agent, said, logged


def test_moving_the_mouse_while_she_thinks_means_a_fresh_look(tmp_path):
    agent, said, logged = live_agent(tmp_path, [step("Clicking.", [act("click", 100, 100)]),
                                                step("Clicking now.", [act("click", 100, 100)]),
                                                step("Done.", status="done")], move_on=[1])
    assert agent.run("click it") == "done"
    assert [c[0] for c in agent.hands.calls] == ["click"]  # the first step was dropped, the second done
    assert "Clicking." not in said  # he never announces a step he dropped
    assert any("fresh look" in line for line in logged)
    assert "moved the mouse while you were thinking" in agent.provider.calls[1]["prompt"]


def test_moving_it_three_looks_in_a_row_hands_the_screen_back_when_set_to_stop(tmp_path):
    agent, said, _ = live_agent(tmp_path, [step("", [act("click", 1, 1)])] * 5, move_on=[1, 2, 3])
    agent.cfg.takeover = "stop"
    assert agent.run("click it") == "stopped"
    assert agent.hands.calls == [] and "using the computer" in said[-1]


def test_using_the_computer_while_she_thinks_makes_her_wait_then_carry_on(tmp_path):
    agent, said, logged = live_agent(tmp_path, [step("", [act("click", 1, 1)])] * 3
                                     + [step("Clicked.", [act("click", 1, 1)], status="done")], move_on=[1, 2, 3])
    agent.resume_after_s, agent.poll_s = 0.02, 0.005
    assert agent.run("click it") == "done"
    assert [c[0] for c in agent.hands.calls] == ["click"]
    assert "Go ahead. I'll carry on when you're done." in said and "Carrying on." in said
    assert "took over the mouse or keyboard" in agent.provider.calls[-1]["prompt"]


class GrabbedOnce(RecordingHands):
    def click(self, *a, **k):
        super().click(*a, **k)
        if not getattr(self, "grabbed", False):
            self.grabbed = True
            self._pos = (900, 900)  # you grab the mouse right after his first click


def grabbed_agent(tmp_path, takeover):
    from skipper.screen.watch import Watchdog

    agent, brain, said, logged, *_ = make(
        tmp_path, [step("", [act("click", 1, 1), act("wait", amount=1), act("click", 2, 2)]),
                   step("Done.", [act("click", 3, 3)], status="done")],
        hands=GrabbedOnce((10, 10)), watchdog_factory=lambda stop, h: Watchdog(stop, h, interval=0.005))
    agent.cfg.takeover = takeover
    agent.resume_after_s, agent.poll_s = 0.05, 0.005
    return agent, brain, said, logged


def test_moving_it_while_she_acts_stops_her_when_set_to_stop(tmp_path):
    agent, _, said, _ = grabbed_agent(tmp_path, "stop")
    assert agent.run("click twice") == "stopped"
    assert [c[0] for c in agent.hands.calls] == ["click"]
    assert "moved the mouse" in said[-2]
    assert said[-1].startswith("I did 1 step(s) before that. Say “undo”")  # what's done, and undo (Q12)


def test_moving_it_while_she_acts_makes_her_let_go_then_carry_on_with_a_fresh_look(tmp_path):
    agent, brain, said, logged = grabbed_agent(tmp_path, "wait")
    assert agent.run("click twice") == "done"
    clicks = [c for c in agent.hands.calls if c[0] == "click"]
    assert len(clicks) == 2  # his first click, then (after a fresh look) the next step's: the rest was dropped
    assert said.count("Go ahead. I'll carry on when you're done.") == 1 and "Carrying on." in said
    assert len(brain.calls) == 2 and "this is a fresh look" in brain.calls[1]["prompt"]


def test_while_she_waits_esc_twice_stops_her_and_a_long_takeover_hands_it_back(tmp_path):
    from skipper.screen.watch import ESC_TWICE, Watchdog

    agent, *_ = make(tmp_path, [])
    agent.poll_s = 0.001
    presses = iter([True, False, True])
    dog = Watchdog(agent.stop, agent.hands, esc_down=lambda: next(presses, True))
    agent.hands.idle_s = lambda: 0.0  # you keep typing
    assert agent._wait_still(dog) == "stopped" and dog.reason == ESC_TWICE

    agent.stop.clear()
    agent.takeover_max_s = 0.02
    assert agent._wait_still(Watchdog(agent.stop, agent.hands)) == "busy"
    agent.hands.idle_s = lambda: 5.0  # you've let go
    agent.resume_after_s, agent.takeover_max_s = 0.01, 5.0
    assert agent._wait_still(Watchdog(agent.stop, agent.hands)) == "still"


def test_typing_in_another_app_is_a_takeover_but_her_own_keys_and_typing_to_her_are_not():
    import threading

    from skipper.screen.watch import TYPED, Watchdog

    hands = RecordingHands((10, 10))
    idle = {"s": 0.0}
    dog = Watchdog(threading.Event(), hands, keys_idle=lambda: idle["s"])
    hands.keyed_at = 99.95  # he pressed a key a moment ago
    dog.check_once(now=100.0)
    assert not dog.stop.is_set()
    idle["s"] = None  # your keyboard is in his bar: you're typing to him
    hands.keyed_at = float("-inf")
    dog.check_once(now=200.0)
    assert not dog.stop.is_set()
    dog.disarm()  # he's thinking: keys don't count
    idle["s"] = 0.0
    dog.check_once(now=300.0)
    assert not dog.stop.is_set()
    dog.arm()
    dog.check_once(now=400.0)
    assert dog.stop.is_set() and dog.reason == TYPED


# ---- which app the keys go to ---------------------------------------------


def test_same_app_matches_short_and_long_names():
    assert same_app("Notes", "notes") and same_app("iTerm", "iTerm2") and same_app("Visual Studio Code", "Code")
    assert same_app("Chrome", "Google Chrome")
    assert not same_app("Notes", "Terminal") and not same_app("", "Notes") and not same_app("Notes", "")
    assert not same_app("Xcode", "Code")


def test_the_prompt_says_which_app_is_in_front():
    assert "In front now, so keys and typing go here: Notes." in build_prompt("t", 1, [], SHOT, 20, "Notes")
    assert "In front now" not in build_prompt("t", 1, [], SHOT, 20, "")  # unknown, as on Linux
    warned = build_prompt("t", 1, [], SHOT, 20, "Terminal", "Terminal")
    assert "the app the user started you from" in warned


def test_she_wont_type_into_the_app_she_was_started_from(tmp_path):
    hands = RecordingHands((10, 10))
    hands.host = hands.front = "Terminal"  # Notes never came forward: keys would land in his own terminal
    agent, brain, said, logged, *_ = make(tmp_path, [
        step("New note.", [act("keys", text="cmd+n"), act("type", text="Groceries")]),
        step("Done.", status="done"),
    ], hands=hands)
    assert agent.run("start a note called Groceries") == "done"
    assert hands.calls == []
    assert "did not press cmd+n: Terminal, the app the user started you from" in brain.calls[1]["prompt"]
    assert "the app the user started you from" in brain.calls[0]["prompt"]
    assert any("that's where I'm running" in line for line in logged)


def test_she_types_when_another_app_is_in_front(tmp_path):
    hands = RecordingHands((10, 10))
    hands.host, hands.front = "Terminal", "Notes"
    agent, *_ = make(tmp_path, [step("", [act("keys", text="cmd+n"), act("type", text="Groceries")]),
                                step("Done.", status="done")], hands=hands)
    assert agent.run("start a note called Groceries") == "done"
    assert hands.calls == [("keys", "cmd+n"), ("type", "Groceries")]


def test_open_app_waits_for_the_app_to_come_forward(tmp_path):
    class SlowNotes(RecordingHands):
        asked = 0

        def front_app(self):
            self.asked += 1
            return "Terminal" if self.asked < 4 else "Notes"  # Notes takes a moment to come forward

    hands = SlowNotes((10, 10))
    hands.host = "Terminal"
    agent, brain, _, logged, _, commands = make(tmp_path, [
        step("", [act("open_app", text="Notes"), act("keys", text="cmd+n")]),
        step("Done.", status="done"),
    ], hands=hands, app_wait_s=2)
    assert agent.run("new note") == "done"
    assert commands == ["open_app Notes"] and hands.calls == [("keys", "cmd+n")]  # typed only once it was in front
    assert "did not come to the front" not in brain.calls[1]["prompt"]
    assert "open_app Notes" not in logged  # the command runner logs it, so he doesn't log it again


def test_open_app_says_so_when_the_app_never_comes_forward(tmp_path):
    hands = RecordingHands((10, 10))
    hands.front = "Terminal"
    agent, brain, *_ = make(tmp_path, [step("", [act("open_app", text="Notes")]), step("Done.", status="done")],
                            hands=hands, app_wait_s=0.2)
    assert agent.run("open Notes") == "done"
    assert "open_app Notes (Notes did not come to the front; Terminal is in front)" in brain.calls[1]["prompt"]


def test_she_pauses_after_a_shortcut_before_typing(tmp_path):
    import time

    class Timed(RecordingHands):
        def __init__(self, *a):
            super().__init__(*a)
            self.at = []

        def press(self, combo):
            super().press(combo)
            self.at.append(time.monotonic())

        def type_text(self, text):
            super().type_text(text)
            self.at.append(time.monotonic())

    hands = Timed((10, 10))
    agent, *_ = make(tmp_path, [step("", [act("keys", text="cmd+n"), act("type", text="Groceries")]),
                                step("Done.", status="done")], hands=hands, key_settle_s=0.2)
    assert agent.run("new note") == "done"
    assert hands.at[1] - hands.at[0] >= 0.19
