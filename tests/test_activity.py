"""The Activity view (plan #11): the task running now, what's coming up, and today's finished tasks with their
steps. The window's drawing code runs here against a stand-in for AppKit; on a Mac it hasn't been looked at."""

import importlib.util
import json
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock

import pytest

from skipper import cli, instant
from skipper.activity import Activity, Finished, Now, Waiting, as_text, coming_up, finished, next_run
from skipper.app.controller import Controller
from skipper.config import Config
from skipper.journal import Journal, Row, Task, kept_words
from skipper.routines import Routines

from test_app import FakeView
from test_wiring import FakeAgent, assistant

FRIDAY = datetime(2026, 12, 25, 18, 40)


def done(a) -> list[Finished]:
    return finished(Journal(a.cfg.home))


# ---- tasks in the journal ---------------------------------------------------------------


def test_a_request_and_its_steps_are_one_task(tmp_path):
    a = assistant(tmp_path, "Noted.\n>> note buy milk\n>> remember I like tea")
    a.handle("note milk, and remember I like tea")
    [task] = done(a)
    assert task.text == "note milk, and remember I like tea" and task.result == "Done" and task.by == ""
    assert len(task.steps) == 2 and "buy milk" in task.steps[0].what and task.steps[0].state == "undo"
    assert a.doing is None and a.journal.task is None


def test_a_question_he_only_answers_is_not_a_task(tmp_path):
    a = assistant(tmp_path, "It's Paris.")
    a.handle("what's the capital of France?")
    assert done(a) == [] and not a.journal.path.exists()


def test_screen_work_is_part_of_the_request_and_says_how_it_ended(tmp_path):
    class Agent(FakeAgent):
        result = "done"

        def run(self, task, look=False, language=""):
            return self.result

    a = assistant(tmp_path, "On it.\n>> screen in Notes, new note")
    a._agent = Agent()
    for result, words in (("done", "Done"), ("stopped", "Stopped"), ("step limit", "Not finished"),
                          ("ready for you", "Ready for you to check"), ("declined", "You said no")):
        a._agent.result = result
        a.handle("make a note")
        assert done(a)[0].result == words and done(a)[0].text == "make a note"
    assert len(done(a)) == 5  # one each, not one for the request and one for its screen work


def test_a_task_from_claude_code_says_so(tmp_path):
    a = assistant(tmp_path, "")
    a.on_screen("open the build page", outside="Claude Code")
    assert [(t.text, t.by) for t in done(a)] == [("open the build page", "Claude Code")]


def test_do_it_again_shows_what_was_done_again(tmp_path):
    a = assistant(tmp_path, "Noted.\n>> note buy milk")
    a.handle("note milk")
    a.handle("do it again")
    assert [t.text for t in done(a)] == ["note milk", "note milk"]


def test_a_task_cut_short_is_not_called_done(tmp_path):
    j = Journal(tmp_path)
    j.task = Task("book a cab")
    j.add("✓ Opened Uber", why="app")  # and then the Mac lost power
    assert finished(Journal(tmp_path))[0].result == "Not finished"

    def boom(*args, **kw):
        raise ValueError("boom")

    a = assistant(tmp_path / "b", "")
    a._agent.run = boom
    with pytest.raises(ValueError):
        a.on_screen("click it")
    assert done(a)[0].result == "Not finished" and a.doing is None


def test_what_you_asked_is_not_kept_when_it_is_private(tmp_path):
    assert kept_words("pay with 4111 1111 1111 1111") == "A request with private details in it"
    assert len(kept_words("word " * 100)) <= 200
    a = assistant(tmp_path, "Noted.\n>> note call the clinic", private="on")
    a.handle("the clinic about my results")
    assert "results" not in a.journal.path.read_text(encoding="utf-8")
    assert done(a)[0].text == "A request in Private mode"


@pytest.mark.parametrize("text", [
    "my wifi password is hunter2, note it", "the OTP is 482913, type it", "my ATM pin is 4821", "my CVV is 123",
    "मेरा पासवर्ड hunter2 है"])
def test_a_password_or_a_code_is_not_kept(text):
    assert kept_words(text) == "A request with private details in it"


def test_only_you_can_read_the_journal(tmp_path):
    j = Journal(tmp_path)
    j.path.write_text("")
    j.path.chmod(0o644)  # one from an earlier version
    j.add("✓ Opened Notes")
    assert j.path.stat().st_mode & 0o077 == 0
    j._trim()
    assert j.path.stat().st_mode & 0o077 == 0


def test_the_journal_switched_off_keeps_nothing(tmp_path):
    a = assistant(tmp_path, "Noted.\n>> note milk", journal="off")
    a.handle("note milk")
    assert not (tmp_path / "journal.jsonl").exists() and a.doing is None


def test_steps_from_before_this_view_and_undo(tmp_path):
    j = Journal(tmp_path)
    j.add("✓ Opened Notes", why="app")
    j.task = Task("remember tea")
    step = j.add("✓ Remembered: tea", undo={"kind": "facts"})
    j.add("↶ Undid: Remembered: tea", undid=step.id)  # from the window, while a task runs: not one of its steps
    task, alone = finished(j)
    assert alone.text == "" and alone.steps[0].what == "Opened Notes"
    assert [s.state for s in task.steps] == ["undone"]
    assert [s.line for s in j.steps()][-1].startswith("↶") and j.steps()[-1].task == ""


def test_an_older_skipper_can_still_read_the_file(tmp_path):
    j = Journal(tmp_path)
    j.task = task = Task("note milk")
    j.add("✓ Saved a note: “milk”")
    j.end_task(task)
    lines = [json.loads(x) for x in j.path.read_text(encoding="utf-8").splitlines()]
    assert [("line" in x) for x in lines] == [False, True, False]  # it skips lines without a "line"


def test_yesterday_is_left_out(tmp_path):
    j = Journal(tmp_path)
    j.task = Task("old", t=time.time() - 3 * 86400)
    j.keep_task(j.task)
    assert finished(j) == []


def test_the_file_is_read_again_when_another_skipper_adds_to_it(tmp_path):
    here, there = Journal(tmp_path), Journal(tmp_path)
    here.add("✓ One")
    assert len(here.steps()) == 1
    there.add("✓ Two")
    assert len(here.steps()) == 2


# ---- coming up ------------------------------------------------------------------------------


def test_when_a_routine_runs_next(tmp_path):
    rs = Routines(tmp_path)
    at = lambda *a: next_run(rs.add(*a), FRIDAY)  # noqa: E731
    assert at("19:00", "daily", "a") == datetime(2026, 12, 25, 19, 0)
    assert at("18:20", "daily", "late, but within its half hour") == datetime(2026, 12, 25, 18, 20)
    assert at("08:00", "daily", "b") == datetime(2026, 12, 26, 8, 0)
    assert at("08:00", "weekdays", "c") == datetime(2026, 12, 28, 8, 0)
    ran = rs.add("18:30", "daily", "d")
    ran.last = "2026-12-25"
    assert next_run(ran, FRIDAY) == datetime(2026, 12, 26, 18, 30)


def test_coming_up_soonest_first(tmp_path):
    rs = Routines(tmp_path)
    rs.add("08:00", "daily", "brief me", True)
    rs.add("", "", "turn on Do Not Disturb", app="Zoom")
    rs.pause(rs.add("07:00", "weekdays", "standup notes").id)
    rings = datetime(2026, 12, 25, 18, 50).timestamp()
    got = coming_up(tmp_path, [("k", "Timer: tea", rings)], "then open Mail", FRIDAY)
    assert [(w.text, w.when, w.button) for w in got] == [
        ("then open Mail", "After this one", "Cancel"),
        ("Timer: tea", "Rings today 18:50", "Cancel"),
        ("brief me", "Tomorrow 08:00, asks you first", "Pause"),
        ("turn on Do Not Disturb", "When Zoom opens", "Pause"),
        ("standup notes", "Paused: Monday 07:00", "Resume")]


def test_a_broken_routine_does_not_empty_the_window(tmp_path):
    Routines(tmp_path).add("08:00", "daily", "brief me")
    data = json.loads((tmp_path / "routines.json").read_text())
    data["routines"].append({"id": "x", "at": "soon", "days": "daily", "request": "?"})
    (tmp_path / "routines.json").write_text(json.dumps(data))
    assert [w.text for w in coming_up(tmp_path, now=FRIDAY)] == ["brief me"]


# ---- the panel -----------------------------------------------------------------------------------


class Slow(FakeAgent):
    """Works until the test lets it go, or Stop."""

    def __init__(self):
        super().__init__()
        self.started, self.go, self.stop = threading.Event(), threading.Event(), threading.Event()

    def run(self, task, look=False, language=""):
        self.log("✓ Clicked New Note")
        self.started.set()
        while not (self.go.is_set() or self.stop.is_set()):
            time.sleep(0.01)
        return "stopped" if self.stop.is_set() else "done"

    def tell(self, text):
        return False


def panel(tmp_path, reply):
    a = assistant(tmp_path, reply, control="live")
    a._agent = agent = Slow()
    agent.log = a._screen_log
    a.speaker.stop = lambda: None
    c = Controller(Config(home=tmp_path), FakeView(), make_assistant=lambda cfg, console: a)
    return c, a, agent


def test_now_shows_the_task_its_steps_and_stop(tmp_path):
    c, a, agent = panel(tmp_path, "On it.\n>> screen in Notes, new note")
    assert c.activity() == Activity()
    c.submit("make a note")
    assert agent.started.wait(3)
    now = c.activity().now
    assert now.text == "make a note" and now.steps == ("Clicked New Note",) and now.state == "Working in your apps"
    assert c.activity().finished == ()  # not in two places
    c.stop()
    c.wait(3)
    after = c.activity()
    assert after.now is None and after.finished[0].result == "Stopped"


def test_a_request_waiting_behind_this_one_can_be_cancelled(tmp_path):
    c, a, agent = panel(tmp_path, "On it.\n>> screen in Notes, new note")
    c.submit("make a note")
    assert agent.started.wait(3)
    c.submit("then open Mail")
    assert c.activity().waiting[0].text == "then open Mail"
    assert c.stop_waiting("next", "")
    agent.go.set()
    c.wait(3)
    assert [f.text for f in c.activity().finished] == ["make a note"]


def test_a_routine_is_marked_and_can_be_paused_and_resumed(tmp_path):
    c, a, agent = panel(tmp_path, "Noted.\n>> note brief")
    c.submit("brief me", suggest=False, by="a routine")
    c.wait(3)
    assert c.activity().finished[0].by == "a routine" and a.asked_by == ""
    r = Routines(tmp_path).add("08:00", "daily", "brief me")
    assert c.stop_waiting("routine", r.id) and c.activity().waiting[0].button == "Resume"
    assert c.stop_waiting("routine", r.id) and c.activity().waiting[0].button == "Pause"
    assert not c.stop_waiting("routine", "gone")


@pytest.mark.parametrize("journal", ["on", "off"])
def test_a_timer_shows_and_can_be_cancelled(tmp_path, journal):
    c, a, agent = panel(tmp_path, "")
    if journal == "off":
        a.journal = a.actions.journal = None
    a.actions.run("timer 10m tea")
    [timer] = c.activity().waiting
    assert timer.text == "Timer: tea" and timer.when.startswith("Rings")
    assert c.stop_waiting("timer", timer.key) and c.activity().waiting == ()
    assert not c.stop_waiting("timer", timer.key)


def test_a_timer_is_still_there_after_a_setting_changes(tmp_path):
    c = Controller(Config(home=tmp_path), FakeView(), make_assistant=lambda cfg, console: assistant(tmp_path, ""))
    before = c.assistant()
    before.actions.run("timer 10m tea")
    c.update("speed", "fastest")
    assert c.assistant() is not before
    [timer] = c.activity().waiting
    assert c.assistant().journal.last().what.startswith("Timer set")  # "undo that" reaches it too
    assert c.stop_waiting("timer", timer.key) and c.activity().waiting == ()


@pytest.mark.parametrize("said", ["show me your activity", "Rohit, show me your activity"])
def test_asking_for_it_while_he_works_does_not_stop_him(tmp_path, said):
    c, a, agent = panel(tmp_path, "On it.\n>> screen in Notes, new note")
    shown = []
    c.assistant()
    a.show_activity = lambda: shown.append(1)
    c.submit("make a note")
    assert agent.started.wait(3)
    assert c.submit(said)  # typed
    c._redirect("show me your activity", "en")  # said, with his name in front
    assert shown == [1, 1] and c.busy and c._pending is None
    agent.go.set()
    c.wait(3)
    assert [f.result for f in c.activity().finished] == ["Done"]


# ---- asking for it ----------------------------------------------------------------------------------


def test_the_words_that_open_it():
    for text in ("show me your activity", "Rohit, open the activity window", "activity dikhao", "एक्टिविटी दिखाओ",
                 "ॲक्टिव्हिटी दाखव"):
        assert instant.asks_activity(text), text
    for text in ("open Activity Monitor", "show me activity in the stock market", "what's an activity"):
        assert not instant.asks_activity(text), text


def test_saying_it_opens_the_window_or_answers_in_a_terminal(tmp_path):
    a = assistant(tmp_path, "from the model")
    a.handle("show me your activity")
    assert a.speaker.said and "from the model" not in a.speaker.said
    opened = []
    a.show_activity = lambda: opened.append(1)
    a.handle("show me your activity")
    assert opened == [1]


def test_in_a_terminal(tmp_path, capsys):
    assert cli.cmd_activity(Config(home=tmp_path)) == 0
    assert "Nothing coming up" in capsys.readouterr().out
    Routines(tmp_path).add("08:00", "daily", "brief me")
    a = assistant(tmp_path, "Noted.\n>> note buy milk")
    a.handle("note milk")
    cli.cmd_activity(Config(home=tmp_path))
    out = capsys.readouterr().out
    assert "brief me" in out and "note milk  [Done]" in out and "buy milk" in out
    assert as_text(Activity(None, (), (Finished("s", "09:00", "", steps=(Row("s", "09:00", "Opened Notes", "", ""),)),))) \
        == ["Today", "  09:00  Opened Notes"]


# ---- the window's code, without a Mac ---------------------------------------------------------------------


def ui_without_a_mac(monkeypatch):
    """app/ui.py with a stand-in for AppKit. (the module, the titles of the buttons it makes)"""
    objc = ModuleType("objc")
    objc.python_method = lambda f: f
    objc.super = super
    appkit, foundation, tools = MagicMock(), MagicMock(), MagicMock()
    for name in ("NSView", "NSPanel", "NSScrollView", "NSWindow", "NSTextField"):
        setattr(appkit, name, type(name, (), {"alloc": classmethod(lambda cls: MagicMock())}))
    foundation.NSObject = type("NSObject", (), {})
    for name, module in (("objc", objc), ("AppKit", appkit), ("Foundation", foundation), ("PyObjCTools", tools)):
        monkeypatch.setitem(sys.modules, name, module)
    path = Path(cli.__file__).parent / "app" / "ui.py"
    spec = importlib.util.spec_from_file_location("skipper.app.ui_without_a_mac", path)
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    buttons = []
    appkit.NSButton.buttonWithTitle_target_action_ = lambda title, *a: buttons.append(title) or MagicMock()
    return ui, buttons


@pytest.mark.skipif(importlib.util.find_spec("AppKit") is not None, reason="a Mac has the real AppKit")
def test_prepared_text_and_about_you_open_in_windows(monkeypatch):
    ui, buttons = ui_without_a_mac(monkeypatch)
    monkeypatch.setattr(ui, "label", lambda *a, **kw: MagicMock())
    monkeypatch.setattr(ui, "on_main", lambda run: run())
    did = []
    me = SimpleNamespace(panel=MagicMock(), pill=MagicMock(), do_it_button=MagicMock(), next_label=MagicMock(),
                         layout=lambda: None, _next_step=did.append, _alert=lambda *a: did.append(a[0]))
    me.panel.isVisible.return_value = False
    me.controller = SimpleNamespace(about=lambda: "I'm in Pune.", set_about=lambda text: 1)
    for name in ("_text_window", "_front", "show_text", "ready", "suggest", "editAbout_", "saveAbout_", "closeReader_"):
        setattr(me, name, getattr(ui.PanelUI, name).__get__(me))
    me.show_text("a brief", "All of it.")
    assert buttons == ["Copy", "Close"]
    me.reader_text.setString_.assert_called_with("All of it.")
    me.closeReader_(None)
    me.editAbout_(None)
    me.saveAbout_(None)
    assert buttons[2:] == ["Save", "Cancel"] and did == ["Some lines weren't saved"]
    me.ready("Ready: a brief")
    assert me.card_ready and me.pill.show.call_args[0][1] == ("Show", "Not now")
    me.pill.show.call_args[1]["once"]["Show"]()
    assert did[-1] == "do"
    me.suggest("Remind me at 5")  # an ordinary next step again
    assert not me.card_ready and "Never for this" in me.pill.show.call_args[0][1]


@pytest.mark.skipif(importlib.util.find_spec("AppKit") is not None, reason="a Mac has the real AppKit")
def test_the_window_draws_every_part_and_its_buttons_work(monkeypatch):
    ui, buttons = ui_without_a_mac(monkeypatch)
    drawn = []
    monkeypatch.setattr(ui, "label", lambda text, *a, **kw: drawn.append(text) or MagicMock())
    monkeypatch.setattr(ui, "text_height", lambda field, width: 20.0)

    did = []
    steps = tuple(Row(str(i), "09:00", f"step {i}", "", state) for i, state in enumerate(["undo", "undone", "", ""]))
    activity = Activity(Now("make a note", "", "Thinking", "18:40", ("Opened Notes",)),
                        (Waiting("routine", "r1", "brief me", "Tomorrow 08:00", "Pause"),),
                        (Finished("t1", "09:00", "tidy up", "Claude Code", "Done", steps),
                         Finished("t2", "08:00", "", steps=steps[:1])))
    me = SimpleNamespace(activity_open=set(), activity_window=MagicMock(), activity_shown=None, note=did.append)
    me.controller = SimpleNamespace(activity=lambda: activity, stop=lambda: did.append("stop"), log=None,
                                    stop_waiting=lambda *a: did.append(a), undo_step=lambda i: f"undid {i}")
    for name in ("_fill_activity", "_draw_activity", "activityButton_"):
        setattr(me, name, getattr(ui.PanelUI, name).__get__(me))
    me._fill_activity()
    assert buttons == ["Stop", "Pause", "Show 4 steps", "Undo"]
    assert "tidy up  (for Claude Code)" in drawn and "step 2" not in drawn
    n = len(drawn)
    me._fill_activity()
    assert len(drawn) == n  # nothing changed: not drawn again, so your scrolling isn't disturbed

    def press(i):
        me.activityButton_(SimpleNamespace(tag=lambda: i))

    press(0)
    press(1)
    press(3)
    assert did == ["stop", ("routine", "r1", "Pause")[:2], "undid 0"]
    buttons.clear()
    press(2)
    assert buttons == ["Stop", "Pause", "Hide steps", "Undo", "Undo"] and "step 2" in drawn and "Taken back" in drawn
