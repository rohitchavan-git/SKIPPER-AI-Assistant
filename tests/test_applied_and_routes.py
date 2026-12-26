"""The list of applications kept as he fills them in (#22), and the surest way first (#4). All with stand-ins."""

import subprocess

import pytest

from skipper import actions as actions_module
from skipper.jobs import Jobs, job_in, says_sent
from skipper.routes import find_shortcut, surest

from test_wiring import FakeAgent, assistant


class Agent(FakeAgent):
    details = known = ""
    result = "ready for you"

    def run(self, task, look=False, language=""):
        self.runs.append((task, look))
        return self.result


def applier(tmp_path, **cfg):
    a = assistant(tmp_path, ">> screen in Chrome, fill in the job application", **{"control": "live", **cfg})
    a._agent = Agent()
    Jobs(tmp_path).set("first_name", "Asha")
    return a


ASK = "apply for the Backend Engineer role at Acme Labs on their site"


def test_a_filled_in_form_is_on_the_list_and_not_as_sent(tmp_path):
    a = applier(tmp_path)
    a.handle(ASK)
    [entry] = Jobs(tmp_path).applied()
    assert (entry.company, entry.role, entry.state) == ("Acme Labs", "Backend Engineer", "filled")
    assert "not marked as sent" in entry.describe() and "I sent it" in a.speaker.said[-1]
    a.handle(ASK)
    assert len(Jobs(tmp_path).applied()) == 1  # never twice
    a.handle("I sent it")
    [entry] = Jobs(tmp_path).applied()
    assert (entry.role, entry.state) == ("Backend Engineer", "")
    a.handle("undo that")
    [entry] = Jobs(tmp_path).applied()
    assert (entry.company, entry.state) == ("Acme Labs", "filled")


@pytest.mark.parametrize("cfg, result", [({"private": "on"}, "done"), ({}, "stopped"), ({}, "step limit"), ({}, "declined")])
def test_when_nothing_is_added(tmp_path, cfg, result):
    a = applier(tmp_path, **cfg)
    a._agent.result = result
    a.handle(ASK)
    assert Jobs(tmp_path).applied() == []


def test_an_unnamed_company_is_asked_for(tmp_path):
    a = applier(tmp_path)
    a.handle("apply for this job")
    assert Jobs(tmp_path).applied() == [] and "tell me the company" in a.speaker.said[-1]


@pytest.mark.parametrize("text, out", [
    (ASK, ("Acme Labs", "Backend Engineer")), ("apply to Tata Consultancy Services", ("Tata Consultancy Services", "")),
    ("apply for this job on LinkedIn", ("", "")), ("fill in the form at Bank of Baroda", ("Bank of Baroda", "")),
    ("apply for the job at The Company", ("", ""))])
def test_which_job(text, out):
    assert job_in(text) == out


@pytest.mark.parametrize("text, who", [
    ("I sent it", ""), ("Yes, I've submitted it.", ""), ("I submitted the application to Acme", "Acme"), ("bhej diya", ""),
    ("मैंने भेज दिया", ""), ("मी अर्ज पाठवला", ""), ("I sent it to my boss yesterday and he said no, what now?", None),
    ("did you send it", None), ("send it", None)])
def test_saying_you_sent_it(text, who):
    assert says_sent(text) == who


def test_other_things_you_sent_are_not_applications(tmp_path):
    a = applier(tmp_path)
    a.provider.text = "ok"
    a.handle("I sent it")  # nothing he filled in: the brain answers
    assert a.speaker.said[-1] == "ok"
    Jobs(tmp_path).filled("Acme")
    a.handle("I sent it to Priya")
    assert a.speaker.said[-1] == "ok" and len(Jobs(tmp_path).applied()) == 1
    a.handle("I sent the application to Globex")
    assert [e.company for e in Jobs(tmp_path).applied()] == ["Globex", "Acme"]


# ---- the surest way -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("task, line", [
    ("turn on dark mode", "toggle dark mode on"), ("In System Settings, turn off wifi", "toggle wifi off"),
    ("set the volume to 40", "volume 40"), ("open the File menu", ""), ("set a timer for 5 minutes", ""), ("brightness up", "brightness up"),
    ("in Notes, start a new note", ""), ("open Notes and write hello", ""), ("search for cheap flights", ""),
    ("turn on Bluetooth", ""), ("stop", ""), ("", ""), ("play music on YouTube", "")])
def test_what_a_command_does_as_well(task, line):
    assert surest(task) == line


def test_the_screen_is_not_used_for_it(tmp_path, monkeypatch):
    a = assistant(tmp_path, ">> screen set the volume to 40", control="live")
    ran = []
    a.actions.run = lambda line: ran.append(line)
    a.handle("make it a bit quieter than it is please")
    assert ran == ["volume 40"] and a._agent.runs == []
    a.cfg.control = "guide"  # there he shows you where it is
    a.handle("show me how to make it quieter")
    assert ran == ["volume 40"] and a._agent.runs == [("set the volume to 40", False)]


class Mac:
    """osascript, defaults and shortcuts; `stuck`: nothing it's told to change does."""

    def __init__(self, stuck=False, names=("Water the plants", "Log water", "Pay rent")):
        self.stuck, self.names, self.level, self.ran = stuck, names, 50, []

    def __call__(self, argv, timeout=10):
        self.ran.append(argv)
        out = ""
        if argv[-1] == "get volume settings":
            out = f"output volume:{self.level}, output muted:false"
        elif argv[-1].startswith("set volume output volume") and not self.stuck:
            self.level = int(argv[-1].split()[-1])
        elif argv[:2] == ["shortcuts", "list"]:
            out = "\n".join(self.names)
        return subprocess.CompletedProcess(argv, 0, out, "")


def mac(tmp_path, monkeypatch, **kw):
    m = Mac(**kw)
    monkeypatch.setattr(actions_module, "_run", m)
    monkeypatch.setattr(actions_module.time, "sleep", lambda s: None)
    a = assistant(tmp_path, "ok")
    a.actions.system = "Darwin"
    return a, m


def test_he_says_so_when_a_setting_did_not_take(tmp_path, monkeypatch):
    a, m = mac(tmp_path, monkeypatch, stuck=True)
    assert "didn't change" in a.actions.run("volume 20") and a.journal.last() is None
    assert "couldn't change" in a.actions.run("toggle dark mode on")
    m.stuck = False
    assert a.actions.run("volume 20") is None and a.journal.last().undo["level"] == 50


def test_a_shortcut_runs_only_after_a_click(tmp_path, monkeypatch):
    from skipper.screen.safety import click_only

    a, m = mac(tmp_path, monkeypatch)
    asked = []
    a.confirm = lambda q: asked.append(q) or False
    assert a.actions.run("shortcut pay rent") == "Okay, I won't."
    assert click_only(asked[0]) and "Pay rent" in asked[0]  # a spoken yes isn't enough
    assert not [x for x in m.ran if x[:2] == ["shortcuts", "run"]] and a.journal.last() is None
    a.confirm = lambda q: True
    assert "has run" in a.actions.run("shortcut pay rent") and ["shortcuts", "run", "Pay rent"] in m.ran


def test_a_shortcut_you_do_not_have(tmp_path, monkeypatch):
    a, m = mac(tmp_path, monkeypatch)
    said = a.actions.run("shortcut water")
    assert "don't have a shortcut" in said and "Water the plants, Log water" in said
    assert find_shortcut("--help", ["Water the plants"]) == ("", [])


def test_the_screen_brain_cannot_run_one():
    from skipper.screen.agent import STEP_SCHEMA

    assert "shortcut" not in STEP_SCHEMA["properties"]["actions"]["items"]["properties"]["do"]["enum"]
