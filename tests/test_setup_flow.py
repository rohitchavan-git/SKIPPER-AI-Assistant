"""Wave 1b, setup: brains found, installed and signed in from SKIPPER (Q8), a first run that ends in a real task
(Q9), one-line install and Check for Updates (Q10), and Copy App Path for the permission lists (Q4)."""

import io
import subprocess
from pathlib import Path

from skipper.app import brains, updates
from skipper.app.firstrun import KEYS, FirstRun

ROOT = Path(__file__).resolve().parent.parent

# ---- brains (Q8) ---------------------------------------------------------------------------------------------


def run_version(argv, **kw):
    return subprocess.CompletedProcess(argv, 0, "codex-cli 0.179.0\n", "")


def test_both_brains_ready():
    found = brains.check(find_codex=lambda: "/x/codex", codex_signed_in=lambda exe: True,
                         find_claude=lambda: "/x/claude", claude_signed_in=lambda exe: True,
                         version_of=lambda exe: (2, 1, 328), run=run_version)
    assert [(b.key, b.version, b.next_step) for b in found] == [("chatgpt", "0.179.0", ""), ("claude-code", "2.1.328", "")]
    assert found[0].status == "Signed in (version 0.179.0)"


def test_what_each_brain_needs_next():
    found = brains.check(find_codex=lambda: None, codex_signed_in=lambda exe: True,
                         find_claude=lambda: "/x/claude", claude_signed_in=lambda exe: False,
                         version_of=lambda exe: (2, 0, 14), run=run_version)
    assert [b.next_step for b in found] == ["install", "sign in"]
    assert found[0].status == "Not installed" and found[1].status == "Installed (version 2.0.14), not signed in"
    old = brains.check(find_codex=lambda: None, codex_signed_in=lambda exe: False, find_claude=lambda: "/x/claude",
                       claude_signed_in=lambda exe: None, version_of=lambda exe: (1, 0, 0), run=run_version)
    assert old[1].next_step == "" and "can't say" in old[1].status


def test_install_commands_are_the_vendors_own():
    assert brains.INSTALL == {"chatgpt": "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
                              "claude-code": "curl -fsSL https://claude.ai/install.sh | bash"}
    assert brains.claude_sign_in_command("/Users/a b/.local/bin/claude") == "'/Users/a b/.local/bin/claude' auth login"


def test_the_device_code_codex_prints():
    out = ("\x1b[1mWelcome to Codex\x1b[0m\nFollow these steps to sign in with ChatGPT using device code "
           "authorization:\n1. Open this link in your browser\n   https://auth.openai.com/codex/device\n"
           "2. Enter this one-time code\n   \x1b[94mABCD-12EFG\x1b[0m\n")
    assert brains.device_code(out) == ("https://auth.openai.com/codex/device", "ABCD-12EFG")
    assert brains.device_code("Starting…") == ("", "")


class FakeLogin:
    def __init__(self, lines, code=0):
        self.stdout, self.code = io.StringIO("".join(lines)), code

    def wait(self):
        return self.code

    def poll(self):
        return self.code


def test_codex_sign_in_shows_the_code_and_says_when_its_done():
    shown, ended, argv_seen = [], [], []

    def popen(argv, **kw):
        argv_seen.append(argv)
        assert "OPENAI_API_KEY" not in kw["env"]
        return FakeLogin(["Open https://auth.openai.com/codex/device\n", "code: WXYZ-98765\n", "Signed in.\n"])

    s = brains.CodexSignIn("/x/codex", lambda u, c: shown.append((u, c)), ended.append, popen=popen)
    s._run()
    assert argv_seen == [["/x/codex", "login", "--device-auth"]]
    assert shown == [("https://auth.openai.com/codex/device", "WXYZ-98765")] and ended == [True]


def test_a_sign_in_that_fails_says_so():
    ended = []
    s = brains.CodexSignIn("/x/codex", lambda u, c: None, ended.append, popen=lambda a, **k: FakeLogin([], 1))
    s._run()
    assert ended == [False]


def test_install_runs_in_terminal_where_you_watch():
    ran = []
    brains.in_terminal('curl -fsSL https://claude.ai/install.sh | bash', run=lambda a, **k: ran.append(a) or
                       subprocess.CompletedProcess(a, 0))
    script = ran[0][2]
    assert ran[0][:2] == ["osascript", "-e"] and 'tell application "Terminal"' in script
    assert 'do script "curl -fsSL https://claude.ai/install.sh | bash"' in script


def test_the_cli_lists_them(monkeypatch, capsys):
    from skipper import cli

    monkeypatch.setattr(brains, "check", lambda: [brains.Brain("chatgpt", "ChatGPT (Codex)"),
                                                  brains.Brain("claude-code", "Claude (Claude Code)", "/x", "2.1.0", True)])
    assert cli.cmd_brains(None, None) == 0
    out = capsys.readouterr().out
    assert "ChatGPT (Codex): Not installed" in out and "skipper brains install chatgpt" in out
    assert "Claude (Claude Code): Signed in (version 2.1.0)" in out and "never reads your sign-in" in out


# ---- the first run (Q9) --------------------------------------------------------------------------------------


def test_the_first_run_step_by_step(tmp_path):
    t = iter(range(1000, 2000, 7))
    fr = FirstRun(tmp_path, now=lambda: next(t))
    assert fr.needed and fr.current().key == "welcome" and fr.position() == (1, 6)
    fr.start()
    fr.done("welcome")
    fr.pass_step("brain")
    fr.done("screen")
    assert fr.current().key == "task" and fr.position() == (4, 6)
    fr.done("task")
    assert fr.seconds_to_first_task() == 21
    for k in ("voice", "shortcut"):
        fr.done(k)
    assert fr.current() is None and not fr.needed
    assert not FirstRun(tmp_path).needed  # kept on disk


def test_a_step_done_before_its_turn_counts(tmp_path):
    fr = FirstRun(tmp_path)
    assert fr.done("shortcut") and not fr.done("shortcut")  # only the first time
    assert not fr.done("dance")
    for k in KEYS[:-1]:
        fr.done(k)
    assert not fr.needed


def test_skip_setup(tmp_path):
    fr = FirstRun(tmp_path)
    fr.skip()
    assert not FirstRun(tmp_path).needed


def test_the_first_task_points_whatever_your_level(tmp_path):
    from test_agent import act, make, step

    agent, brain, said, logged, asked, _ = make(tmp_path, [step("It's here.", [act("point", 100, 100, "Appearance")],
                                                                "done")], control="full", consent=False)
    agent.run("Where is dark mode in System Settings? Point to it.", mode="guide")
    assert agent.mode == "guide" and agent.hands.calls == []


# ---- updates (Q10) -------------------------------------------------------------------------------------------


class FakeTools:
    def __init__(self, before="0.15.0", after="0.16.0", uv_code=0):
        self.versions, self.uv_code, self.ran = [before, after], uv_code, []

    def __call__(self, argv, **kw):
        self.ran.append(argv)
        if argv[1] == "-c":
            return subprocess.CompletedProcess(argv, 0, self.versions.pop(0) + "\n", "")
        return subprocess.CompletedProcess(argv, self.uv_code, "", "error: network unreachable\n")


def test_an_update(tmp_path):
    tools = FakeTools()
    result = updates.upgrade("/tool/python", uv="/x/uv", run=tools)
    assert result.changed and (result.before, result.after) == ("0.15.0", "0.16.0")
    assert ["/x/uv", "tool", "upgrade", "skipper-ai-assistant"] in tools.ran


def test_already_the_newest_and_a_failed_upgrade():
    same = updates.upgrade("/tool/python", uv="/x/uv", run=FakeTools("0.15.0", "0.15.0"))
    assert same.ok and not same.changed
    failed = updates.upgrade("/tool/python", uv="/x/uv", run=FakeTools(uv_code=2))
    assert not failed.ok and failed.detail == "error: network unreachable"


def test_whats_new_from_the_changes_file():
    changes = "# What changed\n\n## 0.17.0\n\n- C\n\n## 0.16.0\n\n- B1\n- B2\n\n## 0.15.0\n\n- A\n"
    assert updates.whats_new(changes, "0.15.0", "0.17.0") == ["C", "B1", "B2"]
    assert updates.whats_new(changes, "0.16.0", "0.16.0") == []
    shipped = updates.changes_file().read_text(encoding="utf-8")
    assert updates.whats_new(shipped, "0.14.0", "0.15.0")  # the file he ships has this version's notes


def test_the_changes_file_ships_with_him():
    assert '"skipper" = ["CHANGES.md"]' in (ROOT / "pyproject.toml").read_text()


def test_reopen_later_waits_for_this_one_to_quit():
    ran = []
    updates.reopen_later(Path("/Users/a/Applications/SKIPPER.app"), run=lambda a, **k: ran.append((a, k)))
    argv, kw = ran[0]
    assert argv[:2] == ["/bin/sh", "-c"] and 'open "/Users/a/Applications/SKIPPER.app"' in argv[2]
    assert kw["start_new_session"] is True


def test_the_one_line_installer():
    text = (ROOT / "install.sh").read_text()
    assert subprocess.run(["sh", "-n", str(ROOT / "install.sh")]).returncode == 0
    for part in ("uname -s", "https://astral.sh/uv/install.sh", "--overrides", "torch; sys_platform == 'never'",
                 "install-app", 'open "$HOME/Applications/SKIPPER.app"'):
        assert part in text
    assert "sudo" not in text


# ---- the panel's menu ------------------------------------------------------------------------------------------


def test_the_menu_has_the_new_windows():
    ui = (ROOT / "src/skipper/app/ui.py").read_text()
    for item in ("Brains…", "Welcome…", "Check for Updates…", "What He Did Today…"):
        assert f'"{item}"' in ui
    perm = (ROOT / "src/skipper/app/permission_window.py").read_text()
    assert '"Copy App Path"' in perm and "copyAppPath_" in perm


def test_a_long_whats_new_says_how_many_more():
    changes = "## 0.2.0\n\n" + "\n".join(f"- item {i}" for i in range(10)) + "\n"
    new = updates.whats_new(changes, "0.1.0", "0.2.0")
    assert len(new) == 6 and new[-1] == "\u2026and 5 more (see the README)"
