"""The journal (plan #7, first slice): every step he takes is recorded, and what he changed in his own files
and settings (a note, a remembered fact, the volume, a timer) can be taken back. Screen steps and opening an
app or a page are recorded with an honest reason they can't."""

import io
import json
import subprocess
import time

from skipper import actions as actions_module
from skipper import cli, instant
from skipper.actions import Actions
from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.journal import MAX_STEPS, Journal, journal_on, screen_why
from skipper.memory import Memory

from test_wiring import FakeAgent, QuietSpeaker, Reply


def make_actions(tmp_path, **kw):
    acts = Actions(Memory(tmp_path), say=lambda _t: None, log=lambda _t: None, **kw)
    acts.journal = Journal(tmp_path)
    return acts


def assistant(tmp_path, reply="", **cfg):
    a = Assistant(Config(home=tmp_path, **cfg), Reply(reply), QuietSpeaker(), Memory(tmp_path),
                  Console("Skipper", stream=io.StringIO()))
    a._agent = FakeAgent()
    return a


# ---- the file ------------------------------------------------------------------


def test_steps_are_added_and_read_back_newest_last(tmp_path):
    j = Journal(tmp_path)
    j.add("✓ Opened Notes", why="app")
    j.add("✓ Saved a note: “milk”", undo={"kind": "note", "line": "- x  milk"})
    steps = j.steps()
    assert [s.line for s in steps] == ["✓ Opened Notes", "✓ Saved a note: “milk”"]
    assert steps[0].why == "app" and steps[0].undo is None
    assert steps[1].undo == {"kind": "note", "line": "- x  milk"} and steps[1].why == ""
    assert steps[1].what == "Saved a note: “milk”"


def test_a_broken_line_is_skipped_not_fatal(tmp_path):
    j = Journal(tmp_path)
    j.add("✓ Opened Notes", why="app")
    with j.path.open("a", encoding="utf-8") as f:
        f.write('{"line": "half wri\n')
    j.add("✓ Volume: up")
    assert [s.line for s in j.steps()] == ["✓ Opened Notes", "✓ Volume: up"]


def test_last_skips_undos_and_what_was_taken_back(tmp_path):
    j = Journal(tmp_path)
    first = j.add("✓ Saved a note: “a”", undo={"kind": "note", "line": "a"})
    second = j.add("✓ Saved a note: “b”", undo={"kind": "note", "line": "b"})
    assert j.last().id == second.id
    j.add("↶ Undid: Saved a note: “b”", undid=second.id)
    assert j.last().id == first.id
    assert j.undone() == {second.id}


def test_undo_that_means_a_step_from_this_run_not_yesterday(tmp_path):
    old = Journal(tmp_path)
    old.add("✓ Saved a note: “old”", undo={"kind": "note", "line": "old"})
    later = Journal(tmp_path)
    later.started = time.time() + 1
    assert later.last() is None
    assert later.last(since=0).what == "Saved a note: “old”"


def test_today_leaves_out_yesterday(tmp_path):
    j = Journal(tmp_path)
    j.add("✓ Opened Notes", why="app")
    lines = j.path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["t"] -= 2 * 86400
    j.path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    j.add("✓ Volume: up")
    assert [s.line for s in j.today()] == ["✓ Volume: up"]


def test_it_keeps_the_newest_steps_when_it_grows(tmp_path, monkeypatch):
    from skipper import journal as journal_module

    monkeypatch.setattr(journal_module, "MAX_BYTES", 2000)
    monkeypatch.setattr(journal_module, "MAX_STEPS", 5)
    j = Journal(tmp_path)
    for i in range(40):
        j.add(f"✓ Volume: {i}")
    lines = [s.line for s in j.steps()]
    assert len(lines) < 40 and lines[-1] == "✓ Volume: 39"
    assert j.path.stat().st_size <= 2000 + 200
    assert MAX_STEPS == 2000  # the real limit


def test_clear_keeps_a_copy(tmp_path):
    j = Journal(tmp_path)
    j.add("✓ Opened Notes", why="app")
    assert j.clear() == 1
    assert j.steps() == [] and (tmp_path / "journal.jsonl.bak").exists()


def test_a_folder_it_cannot_write_never_stops_the_work(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("not a folder")
    assert Journal(blocked).add("✓ Opened Notes") is None


def test_it_can_be_turned_off():
    assert journal_on(Config()) and not journal_on(Config(journal="off"))


def test_screen_lines_say_why_they_cant_be_taken_back():
    assert screen_why("✓ Typed “hello”") == "screen"
    assert screen_why("✓ Clicked “Send”") == "screen"
    assert screen_why("✓ Chose File › Export") == "screen"
    assert screen_why("✓ 10 × 3,200 = 32,000") == "nothing"


# ---- his commands go into it ------------------------------------------------------


def test_a_note_is_recorded_and_taken_back(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("note buy milk")
    acts.run("note call the bank")
    step = acts.journal.last()
    assert step.line == "✓ Saved a note: “call the bank”" and step.undo["kind"] == "note"
    assert acts.undo(step) == (True, "")
    notes = (tmp_path / "notes.md").read_text(encoding="utf-8")
    assert "buy milk" in notes and "call the bank" not in notes
    assert acts.journal.last().line == "✓ Saved a note: “buy milk”"
    assert acts.journal.steps()[-1].line == "↶ Undid: Saved a note: “call the bank”"


def test_a_note_you_already_removed_is_gone(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("note buy milk")
    (tmp_path / "notes.md").write_text("", encoding="utf-8")
    assert acts.undo(acts.journal.last()) == (False, "gone")


def test_remember_and_forget_are_taken_back(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("remember likes chai")
    acts.run("remember lives in Pune")
    acts.run("forget pune")
    assert acts.memory.facts() == ["likes chai"]
    assert acts.undo(acts.journal.last())[0]  # the forget
    assert acts.memory.facts() == ["likes chai", "lives in Pune"]
    assert acts.undo(acts.journal.last())[0]  # remembering Pune
    assert acts.memory.facts() == ["likes chai"]


def test_remembering_a_new_spelling_puts_the_old_one_back(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("remember Likes chai")
    acts.run("remember likes CHAI")
    assert acts.memory.facts() == ["likes CHAI"]
    acts.undo(acts.journal.last())
    assert acts.memory.facts() == ["Likes chai"]


def test_forgetting_nothing_is_not_a_step(tmp_path):
    acts = make_actions(tmp_path)
    assert acts.run("forget tea") == "I didn't have anything like that remembered."
    assert acts.journal.steps() == []


def test_a_timer_is_taken_back_until_it_goes_off(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("timer 5m tea")
    step = acts.journal.last()
    assert step.line == "✓ Timer set for 5 minutes (tea)"
    timer = next(iter(acts._timers.values()))
    assert acts.undo(step) == (True, "")
    assert not timer.is_alive() or timer.finished.is_set()


def test_a_timer_that_went_off_is_gone(tmp_path):
    rang = []
    acts = Actions(Memory(tmp_path), say=rang.append, log=lambda _t: None)
    acts.journal = Journal(tmp_path)
    acts._chime = lambda: None
    acts.run("timer 1s")
    deadline = time.time() + 5
    while not rang and time.time() < deadline:
        time.sleep(0.05)
    assert rang
    assert acts.undo(acts.journal.last()) == (False, "gone")


def test_volume_is_put_back_as_it_was(tmp_path, monkeypatch):
    calls, level = [], [35]

    def fake_run(argv, timeout=10):
        calls.append(argv)
        if argv[-1].startswith("set volume output volume "):
            level[0] = int(argv[-1].split()[-1])
        out = f"output volume:{level[0]}, input volume:50, alert volume:100, output muted:true" \
            if argv[-1] == "get volume settings" else ""
        return subprocess.CompletedProcess(argv, 0, out, "")

    monkeypatch.setattr(actions_module, "_run", fake_run)
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    acts.run("volume 80")
    step = acts.journal.last()
    assert step.undo == {"kind": "volume", "level": 35, "muted": True}
    calls.clear()
    assert acts.undo(step) == (True, "")
    assert calls == [["osascript", "-e", "set volume output volume 35", "-e", "set volume with output muted"]]


def test_opening_is_recorded_but_not_taken_back(tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(actions_module.webbrowser, "open", opened.append)
    acts = make_actions(tmp_path)
    acts.run("search best biryani in Pune")
    step = acts.journal.last()
    assert step.why == "web" and step.undo is None
    assert acts.undo(step) == (False, "web")


def test_an_app_that_isnt_there_is_not_a_step(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module, "_run", lambda argv, timeout=10: subprocess.CompletedProcess(argv, 1, "", ""))
    from skipper import apps

    monkeypatch.setattr(apps, "resolve", lambda name, *a, **k: None)
    monkeypatch.setattr(apps, "suggest", lambda name, *a, **k: [])
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    assert "couldn't find" in acts.run("open_app Nowhere")
    assert acts.journal.steps() == []


def test_a_sum_is_recorded_as_changing_nothing(tmp_path):
    acts = make_actions(tmp_path)
    acts.run("calc 2+2")
    step = acts.journal.last()
    assert step.line.startswith("✓ Worked out") and step.why == "nothing"


def test_a_battery_check_and_a_dry_run_are_not_steps(tmp_path):
    acts = make_actions(tmp_path)
    acts.system = "Plan9"
    acts.run("battery")
    dry = make_actions(tmp_path, dry_run=True)
    dry.run("note not really")
    assert acts.journal.steps() == []


# ---- asking him --------------------------------------------------------------------


def test_he_hears_undo_in_four_languages():
    for said in ["Rohit, undo that", "undo", "take it back", "undo the last thing", "Rohit undo karo",
                 "wapas karo", "वो वापस करो।", "अनडू करो", "परत कर", "ते परत घे"]:
        assert instant.asks_undo(said), said
    for said in ["undo the changes in my document", "undo karo and open Notes", "open notes", "go back"]:
        assert not instant.asks_undo(said), said


def test_he_hears_what_did_you_do_in_four_languages():
    for said in ["what did you do today?", "Rohit, what have you done so far", "what did you just do",
                 "aaj kya kiya", "tumne kya kiya", "आज क्या किया", "आज काय केलं", "तू काय केलंस"]:
        assert instant.asks_what_done(said), said
    for said in ["what did you do to my file", "kya", "what time is it"]:
        assert not instant.asks_what_done(said), said


def test_undo_that_takes_back_his_last_note(tmp_path):
    a = assistant(tmp_path)
    a.actions.run("note buy milk")
    a.handle("Rohit, undo that")
    assert a.speaker.said[-1] == "Done, I took that back: Saved a note: “buy milk”."
    assert "buy milk" not in (tmp_path / "notes.md").read_text(encoding="utf-8")


def test_undo_that_in_marathi_answers_in_marathi(tmp_path):
    a = assistant(tmp_path, reply_language="same")
    a.actions.run("remember likes chai")
    a.handle("परत कर", language="mr")
    assert a.speaker.said[-1] == "झालं, परत घेतलं: Remembered: “likes chai”."
    assert a.memory.facts() == []


def test_undo_after_a_screen_step_goes_to_the_brain(tmp_path):
    a = assistant(tmp_path, reply="Okay, pressing Command Z.\n>> screen press cmd+z")
    a._screen_log("✓ Typed “hello”")
    a.handle("undo that")
    assert a._agent.runs == [("press cmd+z", False)]


def test_undo_says_honestly_what_it_cannot_take_back(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module.webbrowser, "open", lambda url: None)
    a = assistant(tmp_path)
    a.actions.run("search flights to Goa")
    a.handle("undo that")
    assert a.speaker.said[-1].startswith("The last thing I did was this: Searched the web for “flights to Goa”. "
                                         "I can't take a web page back")


def test_undo_with_nothing_done(tmp_path):
    a = assistant(tmp_path)
    a.handle("undo")
    assert a.speaker.said[-1] == "I haven't done anything to take back yet, Boss."


def test_what_did_you_do_today(tmp_path):
    a = assistant(tmp_path)
    a.handle("what did you do today?")
    assert a.speaker.said[-1] == "I haven't done anything yet today."
    a.actions.run("note buy milk")
    a.actions.run("remember likes chai")
    a._screen_log("✓ Clicked “Send”")
    a.handle("what did you do today?")
    assert a.speaker.said[-1] == ("Today I did 3 things. The latest: Clicked “Send”; Remembered: “likes chai”; "
                                  "Saved a note: “buy milk”.")


def test_steps_for_claude_code_say_so(tmp_path):
    a = assistant(tmp_path)
    a.journal.by = "Claude Code"
    a._screen_log("✓ Typed “hi”")
    a.journal.by = ""
    a._screen_log("⚙ looking at the screen")  # not a step
    steps = a.journal.steps()
    assert len(steps) == 1 and steps[0].by == "Claude Code" and steps[0].why == "screen"


def test_a_dry_run_or_a_journal_turned_off_records_nothing(tmp_path):
    a = assistant(tmp_path, dry_run=True)
    a._screen_log("✓ Typed “hi”")
    assert a.journal.steps() == []
    off = assistant(tmp_path, journal="off")
    assert off.journal is None and off.actions.journal is None
    off.actions.run("note still works")
    assert not (tmp_path / "journal.jsonl").exists() or Journal(tmp_path).steps() == []


# ---- the command line ----------------------------------------------------------------


def test_skipper_journal_and_undo(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SKIPPER_HOME", str(tmp_path))
    acts = make_actions(tmp_path)
    acts.run("note buy milk")
    acts.run("calc 2+2")
    assert cli.main(["journal"]) == 0
    out = capsys.readouterr().out
    assert "1" in out and "✓ Saved a note: “buy milk”" in out and "skipper undo 1" in out
    assert "✓ Worked out" in out
    assert cli.main(["undo"]) == 1  # the sum is the last step: nothing to take back
    assert "changed nothing" in capsys.readouterr().out
    assert cli.main(["undo", "1"]) == 0
    assert "took that back" in capsys.readouterr().out
    assert cli.main(["undo", "1"]) == 1
    assert "Already taken back" in capsys.readouterr().out
    cli.main(["journal"])
    assert "(taken back)" in capsys.readouterr().out
    assert cli.main(["undo", "9"]) == 1
    assert cli.main(["journal", "--clear"]) == 0
    assert "Started a new journal" in capsys.readouterr().out
