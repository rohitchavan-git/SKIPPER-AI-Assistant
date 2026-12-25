"""Claude as the brain, through Claude Code (`claude -p`), tested with a stand-in `claude` program."""

import json
import os
import stat
import sys

import pytest

from skipper.config import Config
from skipper.providers import create_provider
from skipper.providers.base import ProviderError
from skipper.providers.claude_code import (
    DEFAULT_MODEL,
    NOT_SIGNED_IN,
    ClaudeCodeProvider,
    child_env,
    explain,
    find_claude,
)

FAKE = r'''import json, os, sys
mode = os.environ.get("FAKE_CLAUDE_MODE", "structured")
stdin = sys.stdin.read()
with open(os.environ["FAKE_CLAUDE_LOG"], "w") as f:
    json.dump({{"argv": sys.argv[1:], "stdin": stdin, "cwd": os.getcwd(),
               "env": sorted(k for k in os.environ if k.startswith(("ANTHROPIC_", "CLAUDE")))}}, f)
print(json.dumps({{"type": "system", "subtype": "init", "model": "x"}}))
step = {{"say": "Pressing Save.", "actions": [], "status": "done", "question": None}}
if mode == "structured":
    print(json.dumps({{"type": "result", "subtype": "success", "result": "", "structured_output": step}}))
elif mode == "text":
    print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "x"}}]}}}}))
    print(json.dumps({{"type": "result", "subtype": "success", "result": "```json\n" + json.dumps(step) + "\n```"}}))
elif mode == "stream":
    for piece in ("Good ", "evening, ", "Boss."):
        print(json.dumps({{"type": "stream_event", "event": {{"type": "content_block_delta",
                                                             "delta": {{"type": "text_delta", "text": piece}}}}}}))
    print(json.dumps({{"type": "result", "subtype": "success", "result": "Good evening, Boss."}}))
elif mode == "signed_out":
    print(json.dumps({{"type": "result", "subtype": "success", "is_error": True,
                       "result": "Invalid API key \u00b7 Please run /login"}}))
    sys.exit(1)
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE.format())
    exe = tmp_path / "claude"  # a shell script: the path to Python may have spaces, which #! can't take
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "log.json"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("CLAUDE_CODE_SIMPLE", "1")
    monkeypatch.setenv("CLAUDECODE", "1")

    def run(mode="structured"):
        monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
        return ClaudeCodeProvider(home=tmp_path, exe=str(exe))

    run.log = lambda: json.loads(log.read_text())
    return run


def test_a_screen_step_sends_the_screenshot_and_gets_the_json_back(fake):
    brain = fake()
    step = brain.step("SYSTEM RULES", "Task: press Save", b"\xff\xd8jpeg", "image/jpeg", {"type": "object"})
    assert step["say"] == "Pressing Save." and step["status"] == "done"
    seen = fake.log()
    content = json.loads(seen["stdin"])["message"]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/jpeg"
    assert content[1] == {"type": "text", "text": "Task: press Save"}
    argv = seen["argv"]
    assert argv[argv.index("--system-prompt") + 1] == "SYSTEM RULES"
    assert argv[argv.index("--model") + 1] == DEFAULT_MODEL
    assert json.loads(argv[argv.index("--json-schema") + 1]) == {"type": "object"}


def test_claude_code_is_only_a_brain_here_no_tools_no_mcp_no_settings(fake):
    fake().step("s", "p", b"img", "image/png", {})
    argv, seen = fake.log()["argv"], fake.log()
    assert argv[argv.index("--tools") + 1] == ""  # it can't run commands or read files
    assert "--strict-mcp-config" in argv and argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert "--no-session-persistence" in argv and "--disable-slash-commands" in argv
    assert seen["cwd"].endswith("claude-work")  # a private empty folder, never yours
    assert seen["env"] == []  # no API key, and nothing from the Claude session SKIPPER may run inside


def test_an_answer_in_a_code_fence_still_works(fake):
    assert fake("text").step("s", "p", b"img", "image/png", {})["say"] == "Pressing Save."


def test_her_spoken_replies_stream_as_they_are_written(fake):
    pieces = list(fake("stream").stream("be brief", [{"role": "user", "content": "hello"}]))
    assert pieces == ["Good ", "evening, ", "Boss."]
    argv = fake.log()["argv"]
    assert "--include-partial-messages" in argv and argv[argv.index("--tools") + 1] == ""


def test_not_signed_in_says_how_to_sign_in(fake):
    with pytest.raises(ProviderError) as e:
        fake("signed_out").step("s", "p", b"img", "image/png", {})
    assert str(e.value) == NOT_SIGNED_IN and "claude auth login" in NOT_SIGNED_IN


def test_errors_are_explained():
    assert "usage limit" in explain("Claude AI usage limit reached", "")
    assert "claude-code:sonnet" in explain("model not found: claude-opus-9", "")
    assert explain("", "boom").startswith("Claude Code failed: boom")


def test_the_newest_claude_code_is_used(tmp_path, monkeypatch):
    old, new = tmp_path / "a" / "claude", tmp_path / "b" / "claude"
    for p in (old, new):
        p.parent.mkdir()
        p.write_text("#!/bin/sh\n")
        p.chmod(0o755)
    monkeypatch.setenv("PATH", f"{old.parent}{os.pathsep}{new.parent}")
    monkeypatch.delenv("SKIPPER_CLAUDE", raising=False)
    monkeypatch.setattr("skipper.providers.claude_code._PLACES", ())
    versions = {str(old): (2, 0, 14), str(new): (2, 1, 328)}
    assert find_claude(version=lambda p: versions[p]) == str(new)  # not the first one on PATH
    monkeypatch.setenv("SKIPPER_CLAUDE", str(old))
    assert find_claude(version=lambda p: versions[p]) == str(old)


def test_child_env_keeps_the_rest(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://localhost:1")
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "x")
    monkeypatch.setenv("LANG", "en_IN.UTF-8")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", "/Users/me/.claude-work-account")
    env = child_env()
    assert "ANTHROPIC_BASE_URL" not in env and "CLAUDE_CODE_SESSION_ID" not in env and env["LANG"] == "en_IN.UTF-8"
    assert env["CLAUDE_CONFIG_DIR"] == "/Users/me/.claude-work-account"  # which sign-in to use: kept


def test_choosing_claude_as_the_brain(tmp_path, monkeypatch):
    monkeypatch.setattr("skipper.providers.claude_code.find_claude", lambda: "/bin/echo")
    brain = create_provider(Config(home=tmp_path, model="claude-code"))
    assert isinstance(brain, ClaudeCodeProvider) and brain.name == f"claude-code:{DEFAULT_MODEL}" and not brain.effort
    fast = create_provider(Config(home=tmp_path, model="claude-code:sonnet", speed="fastest"))
    assert fast.model == "sonnet" and fast.effort == "low"


def test_the_settings_window_offers_both_brains():
    from skipper.app.settings import BRAIN, SETTINGS

    assert BRAIN in SETTINGS and [v for _, v in BRAIN.choices] == ["chatgpt", "claude-code"]
    assert BRAIN.env == "SKIPPER_MODEL"
