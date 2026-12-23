"""FRIDAY.app: the launcher, its PATH, start at login, and the permission note."""

from __future__ import annotations

import plistlib
import subprocess
import sys

import pytest

from friday.app import bundle, permissions
from friday.app.controller import Controller
from friday.config import Config


def test_launcher_source_escapes_paths():
    src = bundle.launcher_source('/Users/a b/py"thon', "/usr/bin:/bin", "/tmp/x.log")
    assert '"/Users/a b/py\\"thon"' in src
    assert '"-m", "friday", "app"' in src
    assert "FRIDAY_APP_BUNDLE" in src and "posix_spawn" in src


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
def test_install_builds_once_and_keeps_the_launcher(tmp_path):
    app = tmp_path / "FRIDAY.app"
    done = bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin")
    exe = app / "Contents" / "MacOS" / "FRIDAY"
    assert exe.exists() and any("launcher" in d for d in done)
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleIdentifier"] == bundle.BUNDLE_ID and info["LSUIElement"] is True
    assert "NSMicrophoneUsageDescription" in info
    before = exe.stat().st_mtime_ns
    again = bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin")
    assert again == ["already up to date"] and exe.stat().st_mtime_ns == before  # same app to macOS
    changed = bundle.install_app(tmp_path / "home", app=app, python="/usr/bin/python3", path="/usr/bin:/bin")
    assert any("launcher" in d for d in changed)
    assert "Mach-O" in subprocess.run(["file", str(exe)], capture_output=True, text=True).stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="builds a Mac app")
def test_a_new_icon_design_is_redrawn_without_rebuilding_the_launcher(tmp_path, monkeypatch):
    drawn = []
    monkeypatch.setattr(bundle, "make_icon", lambda target: (drawn.append(target), target.write_bytes(b"icns")))
    app = tmp_path / "FRIDAY.app"
    bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin")
    exe = app / "Contents" / "MacOS" / "FRIDAY"
    before = exe.stat().st_mtime_ns
    assert len(drawn) == 1
    assert bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin") == [
        "already up to date"]
    monkeypatch.setattr(bundle, "ICON_VERSION", "a-newer-design")
    assert bundle.install_app(tmp_path / "home", app=app, python=sys.executable, path="/usr/bin:/bin") == [
        "drew the icon"]
    assert len(drawn) == 2 and exe.stat().st_mtime_ns == before  # same launcher, so macOS keeps permissions


def test_install_needs_a_compiler(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle.sys, "platform", "darwin")
    with pytest.raises(bundle.InstallError, match="xcode-select"):
        bundle.install_app(tmp_path, app=tmp_path / "F.app", compiler="no-such-compiler-here")


def test_start_at_login(tmp_path):
    agent = tmp_path / "LaunchAgents" / "x.plist"
    assert not bundle.login_enabled(agent)
    bundle.set_login(True, app=tmp_path / "FRIDAY.app", agent=agent)
    assert bundle.login_enabled(agent)
    data = plistlib.loads(agent.read_bytes())
    assert data["RunAtLoad"] is True and data["ProgramArguments"] == ["/usr/bin/open", "-a", str(tmp_path / "FRIDAY.app")]
    bundle.set_login(False, agent=agent)
    assert not bundle.login_enabled(agent)


def test_in_app(monkeypatch):
    monkeypatch.delenv(bundle.IN_APP_ENV, raising=False)
    assert not bundle.in_app()
    monkeypatch.setenv(bundle.IN_APP_ENV, "1")
    assert bundle.in_app()


def test_permission_note():
    assert permissions.note("full", who="FRIDAY", need=[]) is None
    text = permissions.note("full", who="FRIDAY", need=["Screen Recording", "Accessibility"])
    assert "FRIDAY needs Screen Recording and Accessibility" in text and "Permissions…" in text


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
