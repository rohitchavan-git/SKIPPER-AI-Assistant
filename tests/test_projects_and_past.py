"""Memory per project, and the tasks of earlier days (#12)."""

import json
from datetime import datetime

import pytest

from skipper import instant
from skipper.journal import Journal, past_tasks, when_asked
from skipper.memory import Memory, split_project

from test_wiring import assistant

NOW = datetime(2026, 12, 26, 11, 0).timestamp()  # a Saturday


# ---- projects ---------------------------------------------------------------------------------------------


def test_a_projects_facts_come_only_with_the_project(tmp_path):
    a = assistant(tmp_path, "ok\n>> remember for Skipper | the release is on Friday\n>> remember I like tea")
    a.handle("remember this")
    a.provider.text = "ok"
    a.handle("suggest a drink")
    assert "I like tea" in a.provider.system and "on Friday" not in a.provider.system
    assert "projects of theirs: Skipper" in a.provider.system  # by name, so the brain knows to ask for it
    a.handle("when is the skipper release?")
    assert "(Skipper) the release is on Friday" in a.provider.system
    a.handle("and what is left for it?")  # still about it
    assert "on Friday" in a.provider.system


def test_the_mode_with_its_name_brings_them_too(tmp_path):
    Memory(tmp_path).remember("ask Priya for a referral", project="Job hunt")
    a = assistant(tmp_path, "ok", mode="Job hunt")
    a.handle("what's next?")
    assert "ask Priya" in a.provider.system


def test_private_mode_names_no_project(tmp_path):
    Memory(tmp_path).remember("x is y", project="Secret")
    a = assistant(tmp_path, "ok", private="on")
    a.handle("tell me about Secret")
    assert "x is y" not in a.provider.system and "projects of theirs" not in a.provider.system


@pytest.mark.parametrize("arg, out", [
    ("for Skipper | ships Friday", ("Skipper", "ships Friday")),
    ("for the project Skipper | ships Friday", ("Skipper", "ships Friday")),
    ("for lunch I like dosa", ("", "for lunch I like dosa")), ("a | b", ("", "a | b"))])
def test_which_project(arg, out):
    assert split_project(arg) == out


def test_forgetting_a_project_and_taking_that_back(tmp_path):
    a = assistant(tmp_path, "ok")
    m = a.memory
    m.remember("ships Friday", project="Skipper")
    m.remember("uses Python", project="skipper")  # the same one
    m.remember("I like tea")
    assert m.projects() == ["Skipper"]
    a.actions.run("forget project skipper")
    assert m.facts() == ["I like tea"]
    a.handle("undo that")
    assert m.projects() == ["Skipper"] and len(m.facts()) == 3  # still that project's, not everyone's
    assert json.loads(m.export())["facts"][-1]["project"] == "Skipper"


# ---- what he did on earlier days ---------------------------------------------------------------------------


def day(d, h=12):
    return datetime(2026, 12, d, h).timestamp()


@pytest.mark.parametrize("words, first, last", [
    ("yesterday", 25, 26), ("kal", 25, 26), ("today", 26, None), ("this week", 21, None), ("last week", 14, 21),
    ("Monday", 21, 22), ("last saturday", 19, 20), ("on 12/12/2026", 12, 13), ("2026-12-12", 12, 13), ("this month", 1, None)])
def test_which_days(words, first, last):
    start, end = when_asked(words, NOW)
    assert start == day(first, 0) and end == (day(last, 0) if last else NOW + 1)


def test_not_a_day():
    assert when_asked("invoices", NOW) is None and when_asked("31/31/2026", NOW) is None


def journal(tmp_path):
    lines = []
    for i, (d, ask) in enumerate([(12, "rename my invoices"), (24, "book notes"), (25, "invoices into Documents"),
                                  (25, "turn on dark mode")]):
        lines += [{"task": str(i), "t": day(d) + i, "ask": ask, "by": ""}, {"task": str(i), "end": day(d) + i, "result": "done"}]
    lines.append({"line": "\u2713 Moved tax.pdf", "id": "s", "t": day(24), "task": "1"})
    (tmp_path / "journal.jsonl").write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    return Journal(tmp_path)


def test_by_day_and_by_words(tmp_path):
    j = journal(tmp_path)
    assert [t.text for t in past_tasks(j, "yesterday", NOW)[0]] == ["turn on dark mode", "invoices into Documents"]
    assert [t.text for t in past_tasks(j, "my invoices", NOW)[0]] == ["invoices into Documents", "rename my invoices"]
    assert [t.text for t in past_tasks(j, "tax", NOW)[0]] == ["book notes"]  # from one of its steps
    assert past_tasks(j, "the", NOW)[0] == []


@pytest.mark.parametrize("words, when", [
    ("what did you do yesterday?", "yesterday"), ("Rohit, what did you do for me last week", "last week"),
    ("what did you do on Monday", "monday"), ("what have you done this week?", "this week"),
    ("kal kya kiya tha", "kal"), ("कल क्या किया था?", "कल"), ("काल काय केलं?", "काल"),
    ("what did you do", ""), ("what did you do yesterday at the office party", ""), ("kal kya hai", "")])
def test_asked_without_the_brain(words, when):
    assert instant.asks_past(words) == when


def test_the_answer(tmp_path):
    journal(tmp_path)
    a = assistant(tmp_path, "ok")
    assert a.actions.history_text("yesterday", NOW) == "2 things, the latest first: turn on dark mode; invoices into Documents."
    assert a.actions.history_text("rename") == "One thing: rename my invoices (12/12/2026)."
    a.handle("what did you do on 1/1/2020?")
    assert "can't find" in a.speaker.said[-1] and not hasattr(a.provider, "system")
    a.provider.text = ">> history rename invoices"
    a.handle("when did you last rename my invoices?")
    assert "12/12/2026" in a.speaker.said[-1]
    assert len(Journal(tmp_path).tasks()) == 4
