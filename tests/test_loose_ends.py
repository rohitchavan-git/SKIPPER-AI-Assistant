"""The plan's smaller pieces: renames with undo, routines when an app opens, keys in the Keychain, day-first
dates, taking away only the last drawing, and Reduce Motion."""

import subprocess
from datetime import datetime

import pytest

from skipper.actions import ActionRefused, Actions, parse
from skipper.journal import Journal
from skipper.memory import Memory

MON_8 = datetime(2026, 12, 28, 8, 0)


def actions_in(tmp_path):
    a = Actions(Memory(tmp_path / "home"), say=print, log=lambda _l: None)
    a.system, a.home = "Darwin", tmp_path
    a.journal = Journal(tmp_path / "home")
    return a


# ---- renames (#15) ------------------------------------------------------------------------------------------------


def test_rename_keeps_the_extension_and_undo_puts_it_back(tmp_path):
    a = actions_in(tmp_path)
    f = tmp_path / "Documents" / "draft final v2.xlsx"
    f.parent.mkdir()
    f.write_text("x")
    assert a.run(f"rename {f} | Budget 2027") == "Renamed draft final v2.xlsx to Budget 2027.xlsx."
    assert (f.parent / "Budget 2027.xlsx").exists() and not f.exists()
    step = a.journal.last()
    assert step.what == "Renamed draft final v2.xlsx to Budget 2027"
    assert a.undo(step) == (True, "") and f.exists()


def test_rename_never_overwrites_or_leaves_your_home(tmp_path):
    a = actions_in(tmp_path)
    folder = tmp_path / "Documents"
    folder.mkdir()
    (folder / "a.txt").write_text("a")
    (folder / "b.txt").write_text("b")
    assert a.run(f"rename {folder / 'a.txt'} | b.txt").startswith("There's already a file called b.txt")
    assert (folder / "b.txt").read_text() == "b"
    assert a.run(f"rename {folder} | Docs").startswith("I don't rename Documents")  # one of your main folders
    assert a.run("rename /etc/hosts | hosts2").startswith("I don't rename hosts")
    for bad in (f"rename {folder / 'a.txt'} | ../a.txt", f"rename {folder / 'a.txt'} | .hidden", "rename a.txt | b"):
        with pytest.raises(ActionRefused):
            parse(bad)


# ---- routines when an app opens (#25) -----------------------------------------------------------------------------


def test_a_routine_when_an_app_opens(tmp_path):
    from skipper.app.clock import RoutineClock
    from skipper.routines import Routines, split_routine

    assert split_routine("when Microsoft Teams opens ask | mute me") == ("", "daily", "mute me", True,
                                                                        "Microsoft Teams")
    rs = Routines(tmp_path)
    r = rs.add("", "daily", "turn on Do Not Disturb", app="Zoom")
    assert r.describe() == "when Zoom opens: turn on Do Not Disturb"
    assert rs.due(MON_8) == []  # not on the clock
    ran = []
    clock = RoutineClock(rs, busy=lambda: False, run=ran.append, ask=lambda *a: None, now=lambda: MON_8)
    assert clock.app_opened("Safari") == "" and clock.app_opened("zoom") == r.id
    assert ran == ["turn on Do Not Disturb"]
    assert clock.app_opened("Zoom") == ""  # once a day


def test_the_brain_and_the_cli_add_app_routines(tmp_path, capsys):
    from skipper.cli import cmd_routines
    from skipper.config import Config
    from skipper.routines import Routines

    a = actions_in(tmp_path)
    a.memory.home = tmp_path
    assert a.run("routine when Zoom opens | turn on Do Not Disturb").startswith("Done: when Zoom opens")
    assert cmd_routines(Config(home=tmp_path), "add", ["mute", "me"], app="Microsoft Teams") == 0
    assert [r.app for r in Routines(tmp_path).all()] == ["Zoom", "Microsoft Teams"]


# ---- API keys in the Keychain (#18) -------------------------------------------------------------------------------


def test_keys_come_from_the_environment_first_then_the_keychain(monkeypatch):
    from skipper import config

    asked = []

    def security(argv, **kw):
        asked.append(argv)
        return subprocess.CompletedProcess(argv, 0, "sk-from-keychain\n", "")

    monkeypatch.setattr(config, "_security", security)
    monkeypatch.setattr(config.sys, "platform", "darwin")
    config._keychain.clear()
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert config.Config.api_key("groq") == "sk-from-keychain"
    assert asked[0][:7] == ["/usr/bin/security", "find-generic-password", "-s", "SKIPPER", "-a", "GROQ_API_KEY",
                            "-w"]
    config.Config.api_key("groq")
    assert len(asked) == 1  # read once per run
    monkeypatch.setenv("GROQ_API_KEY", "sk-from-env")
    assert config.Config.api_key("groq") == "sk-from-env"
    assert config.Config.api_key("chatgpt") is None  # your plan: no key


def test_skipper_key_set_lets_security_ask_for_it(monkeypatch, capsys):
    from skipper import cli, config

    monkeypatch.setattr(cli.sys, "platform", "darwin")
    ran = []
    assert cli.cmd_key("set", "openai", run=lambda argv: ran.append(argv) or subprocess.CompletedProcess(argv, 0)) == 0
    assert ran == [config.keychain_set_command("OPENAI_API_KEY")]
    assert ran[0][-1] == "-w"  # last, with no value: macOS asks for the key, so it never passes through us
    assert "Saved OPENAI_API_KEY" in capsys.readouterr().out
    assert cli.cmd_key("set", "nobody") == 2
    cli.cmd_key("list", "")
    assert "openai" in capsys.readouterr().out


# ---- day-first dates (#20) ----------------------------------------------------------------------------------------


def test_dates_day_first():
    from skipper.config import Config
    from skipper.everyday import parse_when, split_event
    from skipper.persona import DATES, build_system_prompt

    assert parse_when("05/01/2027 18:30") == datetime(2027, 1, 5, 18, 30)  # 5 January, not 1 May
    assert parse_when("26-12-2026") == datetime(2026, 12, 26, 9, 0)
    assert parse_when("2026-12-26 09:30") == datetime(2026, 12, 26, 9, 30)
    assert parse_when("31/02/2027") is None and parse_when("12/31/2026") is None
    assert split_event("26/12/2026 15:00 30 | Dentist")[1] == datetime(2026, 12, 26, 15, 0)
    assert DATES in build_system_prompt(Config(), [])


# ---- only the last drawing (Q15) ----------------------------------------------------------------------------------


def test_take_away_only_the_last_drawing():
    from skipper.instant import basics
    from skipper.screen.overlay import Overlay

    for said in ("remove the last drawing", "aakhri wala hatao", "आख़िरी निशान हटाओ", "शेवटची खूण काढ"):
        found = basics(said)
        assert found is not None and found.actions == ["clear last"], said
    assert basics("clear my screen").actions == ["clear"]

    class Drawing:
        def __init__(self):
            self.alive = True

        def poll(self):
            return None if self.alive else 0

        def terminate(self):
            self.alive = False

    o = Overlay.__new__(Overlay)
    first, second, ended = Drawing(), Drawing(), Drawing()
    ended.alive = False
    o.drawings = [first, ended, second]
    assert o.clear_drawings(last=True) == 1 and not second.alive and first.alive
    assert o.clear_drawings() == 1 and not first.alive and o.drawings == []


# ---- Reduce Motion (Q16) ------------------------------------------------------------------------------------------


def test_reduce_motion_jumps_instead_of_gliding():
    from skipper.screen.hands import glide_steps

    assert glide_steps(0.12, reduce=False) == 10
    assert glide_steps(0.6, reduce=True) == 1
