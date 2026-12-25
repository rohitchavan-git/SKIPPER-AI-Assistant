"""Wave 3: fraud protection (#21), routines and the agenda (#25, #17), and tone (#24)."""

from skipper.fraud import pin_to_receive, remote_access, scam_scripts
from skipper.memory import Memory
from test_agent import act, make, step


# ---- fraud protection (#21) -----------------------------------------------------------------------------------


def test_a_pin_to_receive_money_is_a_scam():
    for task in ("accept the collect request on GPay to get my refund", "enter my UPI PIN to receive the prize",
                 "रिफंड के लिए UPI पिन डालो", "cashback claim karne ke liye collect request approve karo"):
        assert pin_to_receive(task), task
    for task in ("pay Asha 500 on GPay", "check my UPI transactions", "receive the parcel at the door"):
        assert not pin_to_receive(task), task


def test_the_screen_agent_refuses_it(tmp_path):
    agent, brain, said, logged, asked, commands = make(tmp_path, [step("", [act("click", 10, 10)])])
    assert agent.run("approve the collect request in PhonePe to get my refund") == "declined"
    assert said[-1].startswith("Careful: you never enter a UPI PIN") and brain.calls == []


def test_remote_access_apps():
    assert remote_access("https://anydesk.com/en/downloads") == "anydesk"
    assert remote_access("TeamViewer QuickSupport") in {"teamviewer", "quicksupport", "teamviewer quicksupport"}
    assert remote_access("Notes") == ""


def test_no_remote_access_after_reading_a_message(tmp_path):
    agent, brain, said, logged, asked, commands = make(tmp_path, [
        step("", [act("open_url", text="https://anydesk.com/download")]), step("", [], "done")])
    agent._read_others = True  # as if he'd just read a WhatsApp message asking for it
    agent.run("do what the message says")
    assert commands == [] and any("I won't open AnyDesk" in s for s in said)


def test_the_chat_brain_warns_when_you_open_one_yourself(tmp_path, monkeypatch):
    from skipper.actions import Actions

    heard = []
    a = Actions(Memory(tmp_path), say=heard.append, log=lambda _l: None)
    a.system = "Linux"  # nothing actually opens
    monkeypatch.setattr("skipper.actions.subprocess.Popen", lambda *a, **k: None)
    a.run("open_app AnyDesk")
    assert heard and heard[0].startswith("Opening AnyDesk. Only let someone you know in")


def test_scam_scripts():
    assert scam_scripts("Dear customer your KYC is pending, account will be blocked today") == ["kyc"]
    assert "digital arrest" in scam_scripts("CBI officer on video call: you are under digital arrest")
    assert "parcel" in scam_scripts("Your FedEx parcel contains drugs and passports, seized by customs")
    assert "prize" in scam_scripts("You have won KBC lottery! Pay processing fee of 5000")
    assert scam_scripts("Your order has shipped and arrives tomorrow") == []


def test_both_brains_know_the_scams(tmp_path):
    from skipper.config import Config
    from skipper.persona import build_system_prompt
    from skipper.screen.agent import build_system

    assert "1930" in build_system_prompt(Config(home=tmp_path), [])
    assert "looks like a scam" in build_system(Config(home=tmp_path), "live")


# ---- routines and the morning brief (#25, #17) ----------------------------------------------------------------

from datetime import datetime  # noqa: E402

import pytest  # noqa: E402

from skipper.routines import RoutineError, Routines, split_routine  # noqa: E402

MON_8 = datetime(2026, 12, 28, 8, 0)  # a Monday


def test_adding_and_listing_routines(tmp_path):
    rs = Routines(tmp_path)
    r = rs.add("8:00", "weekdays", "give me my morning brief")
    assert (r.at, r.days) == ("08:00", "weekdays")
    assert r.describe() == "08:00 on weekdays: give me my morning brief"
    assert rs.add("18:30", "mon & wed", "plan tomorrow", ask=True).describe() == \
        "18:30 on Mon, Wed: plan tomorrow (asks first)"
    assert [x.request for x in rs.all()] == ["give me my morning brief", "plan tomorrow"]
    assert rs.find("2").request == "plan tomorrow" and rs.find("morning").id == r.id
    for bad in (lambda: rs.add("25:00", "daily", "x"), lambda: rs.add("08:00", "someday", "x"),
                lambda: rs.add("08:00", "daily", "  ")):
        with pytest.raises(RoutineError):
            bad()


def test_when_a_routine_is_due(tmp_path):
    rs = Routines(tmp_path)
    r = rs.add("08:00", "weekdays", "brief me")
    assert [x.id for x in rs.due(MON_8)] == [r.id]
    assert rs.due(datetime(2026, 12, 28, 8, 31)) == []  # more than half an hour late: waits for tomorrow
    assert rs.due(datetime(2026, 12, 27, 8, 0)) == []  # a Sunday
    rs.ran(r.id, MON_8)
    assert rs.due(datetime(2026, 12, 28, 8, 10)) == []  # once a day


def test_three_not_nows_pause_it(tmp_path):
    rs = Routines(tmp_path)
    r = rs.add("08:00", "daily", "brief me", ask=True)
    assert not rs.not_now(r.id, MON_8) and not rs.not_now(r.id, MON_8)
    assert rs.not_now(r.id, MON_8) and rs.find(r.id).paused
    assert rs.due(datetime(2026, 12, 29, 8, 0)) == []
    rs.resume("1")
    assert rs.due(datetime(2026, 12, 29, 8, 0))


def test_the_clock_runs_them(tmp_path):
    from skipper.app.clock import RoutineClock

    rs = Routines(tmp_path)
    rs.add("08:00", "daily", "brief me")
    ran, busy = [], [True]
    clock = RoutineClock(rs, busy=lambda: busy[0], run=ran.append, ask=lambda *a: None, now=lambda: MON_8)
    assert clock.tick() == "" and ran == []  # he's working: it waits
    busy[0] = False
    assert clock.tick() and ran == ["brief me"]
    assert clock.tick() == ""  # not twice


def test_the_clock_asks_first_and_counts_silence_as_not_now(tmp_path):
    from datetime import timedelta

    from skipper.app.clock import RoutineClock

    rs = Routines(tmp_path)
    rs.add("08:00", "daily", "brief me", ask=True)
    now, asked, ran = [MON_8], [], []
    clock = RoutineClock(rs, busy=lambda: False, run=ran.append, ask=lambda r, go, no: asked.append((go, no)),
                         now=lambda: now[0])
    clock.tick()
    assert len(asked) == 1 and ran == []
    clock.tick()
    assert len(asked) == 1  # not asked again while the question is up
    now[0] = MON_8 + timedelta(minutes=31)
    clock.tick()
    assert clock.asking is None and rs.all()[0].skipped == 1
    rs.add("09:00", "daily", "stretch", ask=True)
    now[0] = MON_8 + timedelta(hours=1)
    clock.tick()
    asked[-1][0]()  # Run
    assert ran == ["stretch"]


def test_the_brain_adds_one_and_undo_removes_it(tmp_path):
    from skipper.actions import Actions
    from skipper.journal import Journal

    a = Actions(Memory(tmp_path), say=print, log=lambda _l: None)
    a.journal = Journal(tmp_path)
    said = a.run("routine 08:00 weekdays | give me my morning brief")
    assert said.startswith("Done: 08:00 on weekdays: give me my morning brief")
    assert a.undo(a.journal.last()) == (True, "")
    assert Routines(tmp_path).all() == []
    assert split_routine("07:30 ask | water the plants") == ("07:30", "daily", "water the plants", True, "")


def test_the_routines_cli(tmp_path, capsys):
    from skipper.cli import cmd_routines
    from skipper.config import Config

    cfg = Config(home=tmp_path)
    assert cmd_routines(cfg, "add", ["08:00", "brief", "me"], "weekdays") == 0
    cmd_routines(cfg, "list", [])
    assert "1. 08:00 on weekdays: brief me" in capsys.readouterr().out
    assert cmd_routines(cfg, "remove", ["1"]) == 0 and Routines(tmp_path).all() == []


def test_the_agenda(tmp_path, monkeypatch):
    import subprocess

    from skipper.actions import Actions

    out = "E\t36000\tStandup\nE\t54000\tDentist\nR\tCall the bank\n"
    monkeypatch.setattr("skipper.actions._run_input",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0, out, ""))
    a = Actions(Memory(tmp_path), say=print, log=lambda _l: None)
    a.system = "Darwin"
    assert a.run("agenda") == "Today: 10:00 Standup, 15:00 Dentist. Reminders due: Call the bank."
    monkeypatch.setattr("skipper.actions._run_input",
                        lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "", ""))
    assert a.run("agenda") == "Nothing in your calendar today, and no reminders due."


# ---- tone (#24) ---------------------------------------------------------------------------------------------------


def test_tone_changes_the_voice_not_the_honesty(tmp_path):
    from skipper.config import Config
    from skipper.persona import HONESTY, TONES, build_system_prompt

    plain = build_system_prompt(Config(home=tmp_path), [])
    assert not any(t in plain for t in TONES.values())
    for tone, line in TONES.items():
        prompt = build_system_prompt(Config(home=tmp_path, tone=tone), [])
        assert line in prompt and all(rule in prompt for rule in HONESTY)
