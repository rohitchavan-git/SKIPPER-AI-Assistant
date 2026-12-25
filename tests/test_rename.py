"""He was FRIDAY before 0.15. Every name is SKIPPER's now: the command, the settings, his folder, the app's
ID and launcher. What you set up under the old name still works: old settings are read, the old folder
moves over once, and installing the app retires the old one to the Trash."""

import os
import plistlib
from pathlib import Path

from skipper.app import bundle
from skipper.app.settings import save
from skipper.config import Config, default_home, move_old_home, setting
from skipper.speech.stt import spoken_wake_word, whisper_prompt
from skipper.wake import find_wake


def old_app(folder: Path, name: str = "FRIDAY.app") -> Path:
    app = folder / name
    exe = app / "Contents" / "MacOS" / bundle.OLD_EXE
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"the old launcher")
    return app


def test_every_name_is_skippers():
    assert bundle.INFO["CFBundleName"] == bundle.INFO["CFBundleDisplayName"] == "SKIPPER"
    assert bundle.INFO["CFBundleIdentifier"] == bundle.BUNDLE_ID == "local.skipper.assistant"
    assert bundle.INFO["CFBundleExecutable"] == bundle.EXE == "SKIPPER"
    assert bundle.APP_PATH.name == "SKIPPER.app" and bundle.LOGIN_AGENT.name == "local.skipper.assistant.plist"
    src = bundle.launcher_source()
    assert "Application Support/SKIPPER/launch.conf" in src and '"-m", "skipper", "app"' in src
    assert "friday" not in src.lower()


def test_installing_moves_the_old_app_to_the_trash_and_keeps_start_at_login(tmp_path):
    old = old_app(tmp_path)
    old_agent, agent = tmp_path / "local.friday.assistant.plist", tmp_path / "local.skipper.assistant.plist"
    old_agent.write_bytes(plistlib.dumps({"Label": bundle.OLD_BUNDLE_ID}))
    old_conf = tmp_path / "FRIDAY" / "launch.conf"
    old_conf.parent.mkdir()
    old_conf.write_text("/py\n/bin\n/log\n")
    trash, app = tmp_path / "Trash", tmp_path / "SKIPPER.app"
    done = bundle.retire_old_app(app, old, agent, old_agent, old_conf, trash)
    assert not old.exists() and (trash / "FRIDAY.app" / "Contents" / "MacOS" / "FRIDAY").exists()  # never deleted
    assert "moved the old FRIDAY.app (FRIDAY's) to the Trash" in done[0] and "permissions once more" in done[0]
    assert not old_agent.exists() and plistlib.loads(agent.read_bytes())["ProgramArguments"][-1] == str(app)
    assert done[1] == "moved Start at Login over to SKIPPER.app"
    assert not old_conf.exists() and not old_conf.parent.exists()
    assert bundle.retire_old_app(app, old, agent, old_agent, old_conf, trash) == []  # done once


def test_a_skipper_app_still_holding_the_old_launcher_is_retired_too(tmp_path):
    app, trash = old_app(tmp_path, "SKIPPER.app"), tmp_path / "Trash"
    (trash / "SKIPPER.app").mkdir(parents=True)  # one like it is in the Trash already
    done = bundle.retire_old_app(app, None, tmp_path / "agent.plist", None, None, trash)
    assert not app.exists() and (trash / "SKIPPER 2.app").exists() and "SKIPPER 2.app" in done[0]
    assert not (tmp_path / "agent.plist").exists()  # Start at Login wasn't on: still off


def test_old_settings_are_read_until_saved_again(tmp_path, monkeypatch):
    monkeypatch.setenv("FRIDAY_CONTROL", "full")
    monkeypatch.setenv("FRIDAY_REPLY_LANGUAGE", "mr")
    assert Config.load(home=tmp_path).control == "full" and setting("REPLY_LANGUAGE") == "mr"
    monkeypatch.setenv("SKIPPER_CONTROL", "live")
    assert Config.load(home=tmp_path).control == "live"  # the new name wins
    env = tmp_path / ".env"
    env.write_text("# FRIDAY settings (friday reads these on start)\nFRIDAY_CONTROL=full\nFRIDAY_VOICE=Lekha\n"
                   "OPENAI_API_KEY=sk-test-not-real\n")
    save(env, {"control": ""})  # back to the default: the old line goes, or it would come back
    assert env.read_text() == ("# SKIPPER settings (skipper reads these on start)\nFRIDAY_VOICE=Lekha\n"
                               "OPENAI_API_KEY=sk-test-not-real\n")
    assert "FRIDAY_CONTROL" not in os.environ and "SKIPPER_CONTROL" not in os.environ


def test_the_old_folder_moves_over_once(tmp_path):
    old, new = tmp_path / ".friday", tmp_path / ".skipper"
    (old / "memory.json").parent.mkdir()
    (old / "memory.json").write_text('["likes chai"]')
    environ = {}
    assert move_old_home(new, old, environ).startswith(f"Moved your settings, memory and notes from {old} to {new}")
    assert not old.exists() and (new / "memory.json").read_text() == '["likes chai"]'
    assert move_old_home(new, old, environ) == ""  # nothing left to move
    old.mkdir()
    assert move_old_home(new, old, environ) == "" and old.exists()  # both there: neither is touched
    assert move_old_home(tmp_path / "x", old, {"SKIPPER_HOME": "/somewhere"}) == ""  # a folder you chose


def test_the_folder_is_skippers(monkeypatch):
    monkeypatch.delenv("SKIPPER_HOME")
    assert default_home() == Path("~/.skipper").expanduser()
    monkeypatch.setenv("FRIDAY_HOME", "/old/place")  # chosen before 0.15
    assert default_home() == Path("/old/place")


def test_rohit_wakes_him_and_his_name_is_skipper():
    cfg = Config()
    assert (cfg.name, cfg.wake_word) == ("Skipper", "rohit")
    assert find_wake("Rohit, do a new note called Groceries", cfg.wake_word) == (True, "do a new note called Groceries")
    assert find_wake("ROHIT do open Safari", cfg.wake_word) == (True, "do open Safari")
    assert spoken_wake_word(cfg) == "Rohit" and spoken_wake_word(Config(wake_word="skipper")) == "Skipper"
    assert find_wake("स्किपर, नोट्स खोलो", "skipper") == (True, "नोट्स खोलो")
    assert whisper_prompt("hi", "Rohit").startswith("रोहित, Rohit.")
    assert whisper_prompt("hi", "Skipper").startswith("स्किपर, Skipper.")
