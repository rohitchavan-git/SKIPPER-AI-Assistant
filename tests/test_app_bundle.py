"""SKIPPER.app: the launcher, its PATH, start at login, and the permission note."""

from __future__ import annotations

import plistlib
import subprocess
import sys

import pytest

from skipper.app import bundle, permissions
from skipper.app.controller import Controller
from skipper.config import Config


def test_the_launcher_has_nothing_built_in():
    src = bundle.launcher_source()
    assert "launch.conf" in src and '"-m", "skipper", "app"' in src
    assert "SKIPPER_APP_BUNDLE" in src and "posix_spawn" in src
    assert "/Users/" not in src and "PATH_VALUE" not in src  # the same bytes on every Mac, in every version


def test_launch_conf_is_three_lines_and_refuses_line_breaks():
    assert bundle.launch_conf_text("/py", "/usr/bin:/bin", "/l.log") == "/py\n/usr/bin:/bin\n/l.log\n"
    with pytest.raises(bundle.InstallError):
        bundle.launch_conf_text("/py\nx", "/bin", "/l.log")


def test_skipper_takes_the_path_from_launch_conf(tmp_path):
    conf = tmp_path / "launch.conf"
    env = {"PATH": "/old/built/in"}
    bundle.apply_launch_conf(conf, env)  # no file: nothing changes
    assert env["PATH"] == "/old/built/in"
    conf.write_text("/py\n/new/bin:/usr/bin\n/l.log\n")
    bundle.apply_launch_conf(conf, env)
    assert env["PATH"] == "/new/bin:/usr/bin"


def test_skipper_app_opens_the_installed_app(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle.sys, "platform", "darwin")
    monkeypatch.delenv(bundle.IN_APP_ENV, raising=False)
    ran = []
    run = lambda args, check: (ran.append(args), subprocess.CompletedProcess(args, 0))[1]  # noqa: E731
    app = tmp_path / "SKIPPER.app"
    assert not bundle.open_installed(app, run=run) and not ran  # not installed: the panel starts here
    (app / "Contents" / "MacOS").mkdir(parents=True)
    (app / "Contents" / "MacOS" / "SKIPPER").write_bytes(b"x")
    assert bundle.open_installed(app, run=run) and ran == [["/usr/bin/open", str(app)]]
    monkeypatch.setenv(bundle.IN_APP_ENV, "1")
    assert not bundle.open_installed(app, run=run)  # SKIPPER.app itself starts the panel


def test_app_path_keeps_the_terminals_path_and_adds_common_places():
    path = bundle.app_path_env("/my/bin:/usr/bin")
    parts = path.split(":")
    assert parts[:2] == ["/my/bin", "/usr/bin"]
    assert "/opt/homebrew/bin" in parts and parts.count("/usr/bin") == 1


def test_app_path_leaves_out_folders_that_change_every_session():
    path = bundle.app_path_env("/Users/me/.claude/rm-guard/925dbe34:/opt/homebrew/bin:/private/tmp/x/bin:"
                               "/var/folders/f5/T/bin:/opt/homebrew/bin:/my/bin")
    assert path.split(":")[:2] == ["/opt/homebrew/bin", "/my/bin"]
    other = bundle.app_path_env("/Users/me/.claude/rm-guard/1111:/opt/homebrew/bin:/my/bin")
    assert path == other  # the same launcher, session after session


@pytest.mark.skipif(sys.platform != "darwin", reason="builds a Mac app")
def test_install_builds_once_and_never_changes_the_launcher(tmp_path):
    app, conf = tmp_path / "SKIPPER.app", tmp_path / "conf" / "launch.conf"
    done = bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin", conf=conf)
    exe = app / "Contents" / "MacOS" / "SKIPPER"
    assert exe.exists() and any("launcher" in d for d in done)
    assert conf.read_text().splitlines()[0] == sys.executable
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == bundle.BUNDLE_ID and info["LSUIElement"] is True
    assert "NSMicrophoneUsageDescription" in info
    before = exe.read_bytes()
    again = bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin", conf=conf)
    assert again == ["already up to date"]
    changed = bundle.install_app(tmp_path / "home", app=app, python="/usr/bin/python3", path="/my/bin", conf=conf)
    assert changed == ["set what SKIPPER starts (launch.conf)"]  # a new Python and PATH: same launcher
    assert exe.read_bytes() == before  # the same app to macOS, so its permissions keep working
    assert conf.read_text().splitlines()[:2] == ["/usr/bin/python3", bundle.app_path_env("/my/bin")]
    assert "Mach-O" in subprocess.run(["file", str(exe)], capture_output=True, text=True).stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="builds a Mac app")
def test_the_launcher_starts_what_launch_conf_says(tmp_path):
    app, home = tmp_path / "SKIPPER.app", tmp_path / "me"
    conf = home / "Library" / "Application Support" / "SKIPPER" / "launch.conf"  # where the launcher looks
    fake = tmp_path / "fake python"
    fake.write_text('#!/bin/sh\necho "args=$* path=$PATH app=$SKIPPER_APP_BUNDLE"\nexit 7\n')
    fake.chmod(0o755)
    bundle.install_app(tmp_path / "home", app=app, python=str(fake), path="/a/bin", conf=conf)
    r = subprocess.run([str(app / "Contents" / "MacOS" / "SKIPPER")], env={"HOME": str(home)}, timeout=10)
    assert r.returncode == 7  # the child's exit code comes back
    logged = (tmp_path / "home" / "app-output.log").read_text()
    assert f"args=-m skipper app path={bundle.app_path_env('/a/bin')} app=1" in logged


@pytest.mark.skipif(sys.platform != "darwin", reason="builds a Mac app")
def test_a_new_icon_design_is_redrawn_without_rebuilding_the_launcher(tmp_path, monkeypatch):
    drawn = []
    monkeypatch.setattr(bundle, "make_icon", lambda target: (drawn.append(target), target.write_bytes(b"icns")))
    app, conf = tmp_path / "SKIPPER.app", tmp_path / "launch.conf"
    bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin", conf=conf)
    exe = app / "Contents" / "MacOS" / "SKIPPER"
    before = exe.stat().st_mtime_ns
    assert len(drawn) == 1
    assert bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin",
                              conf=conf) == ["already up to date"]
    monkeypatch.setattr(bundle, "ICON_VERSION", "a-newer-design")
    assert bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin",
                              conf=conf) == ["drew the icon"]
    assert len(drawn) == 2 and exe.stat().st_mtime_ns == before  # same launcher, so macOS keeps permissions


def test_install_needs_a_compiler(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle.sys, "platform", "darwin")
    with pytest.raises(bundle.InstallError, match="xcode-select"):
        bundle.install_app(tmp_path, app=tmp_path / "F.app", compiler="no-such-compiler-here",
                           conf=tmp_path / "launch.conf")


def test_start_at_login(tmp_path):
    agent = tmp_path / "LaunchAgents" / "x.plist"
    assert not bundle.login_enabled(agent)
    bundle.set_login(True, app=tmp_path / "SKIPPER.app", agent=agent)
    assert bundle.login_enabled(agent)
    data = plistlib.loads(agent.read_bytes())
    assert data["RunAtLoad"] is True and data["ProgramArguments"] == ["/usr/bin/open", "-a", str(tmp_path / "SKIPPER.app")]
    bundle.set_login(False, agent=agent)
    assert not bundle.login_enabled(agent)


def test_in_app(monkeypatch):
    monkeypatch.delenv(bundle.IN_APP_ENV, raising=False)
    assert not bundle.in_app()
    monkeypatch.setenv(bundle.IN_APP_ENV, "1")
    assert bundle.in_app()


def test_permission_note():
    assert permissions.note("full", who="SKIPPER", need=[]) is None
    text = permissions.note("full", who="SKIPPER", need=["Screen Recording", "Accessibility"])
    assert "SKIPPER needs Screen Recording and Accessibility" in text and "Permissions…" in text


class View:
    def __init__(self):
        self.lines = []

    def set_state(self, s): pass
    def you(self, t): self.lines.append(t)
    def her(self, t): pass
    def note(self, t): pass
    def level(self, v): pass
    def ask(self, q): pass
    def release_focus(self): pass


class Quiet:
    def __init__(self, cfg, out):
        self.speaker, self.history = None, []

    def handle(self, text, language=""):
        return True


def test_typed_requests_are_logged(tmp_path):
    log = []
    c = Controller(Config(home=tmp_path), View(), make_assistant=Quiet, log=log.append)
    c.submit("open Notes")
    c.wait(5)
    assert "you (typed): open Notes" in log


def test_choosing_a_control_level_asks_for_what_it_needs(tmp_path):
    asked = []
    c = Controller(Config(home=tmp_path, control="guide"), View(), make_assistant=Quiet, log=lambda line: None)
    c.on_control = asked.append
    c.update("control", "full")
    c.update("control", "full")  # no change: nothing asked again
    c.update("voice", "Moira")
    assert asked == ["full"]
