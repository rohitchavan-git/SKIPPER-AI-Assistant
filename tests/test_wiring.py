"""Chat and voice hand tasks to the screen agent; instructions, memory and the new commands."""

import io

from skipper import cli
from skipper.assistant import Assistant
from skipper.config import Config
from skipper.console import Console
from skipper.memory import Memory
from skipper.persona import build_system_prompt


class QuietSpeaker:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def stop(self):
        pass

    def wait(self, timeout=None):
        return True

    busy = False


class Reply:
    name = "chatgpt"

    def __init__(self, text):
        self.text = text

    def stream(self, system, messages):
        self.system = system
        yield self.text


class FakeAgent:
    def __init__(self):
        self.runs = []

    def run(self, task, look=False, language=""):
        self.runs.append((task, look))
        return "done"


def assistant(tmp_path, reply, **cfg):
    a = Assistant(Config(home=tmp_path, **cfg), Reply(reply), QuietSpeaker(), Memory(tmp_path),
                  Console("Skipper", stream=io.StringIO()))
    a._agent = FakeAgent()
    return a


def test_screen_lines_go_to_the_agent(tmp_path):
    a = assistant(tmp_path, "On it, Boss.\n>> screen in Notes, start a new note titled Groceries")
    a.handle("make a grocery note")
    assert a._agent.runs == [("in Notes, start a new note titled Groceries", False)]
    assert a.speaker.said == ["On it, Boss."]


def test_look_lines_ask_the_agent_about_the_screen(tmp_path):
    a = assistant(tmp_path, "Let me look.\n>> look what is this error")
    a.handle("what's this error?")
    assert a._agent.runs == [("what is this error", True)]


def test_no_actions_means_no_screen(tmp_path):
    a = assistant(tmp_path, ">> screen click the button", actions=False)
    a.handle("click it")
    assert a._agent.runs == []


def test_other_commands_still_use_the_command_gate(tmp_path):
    a = assistant(tmp_path, ">> remember Boss likes tea", dry_run=False)
    a.handle("remember that I like tea")
    assert a._agent.runs == [] and Memory(tmp_path).facts() == ["Boss likes tea"]


def test_the_persona_offers_the_screen_only_when_control_is_on():
    on = build_system_prompt(Config(control="guide"), [])
    off = build_system_prompt(Config(control="off"), [])
    assert ">> screen" in on and ">> look" in on
    assert ">> screen <" not in off and ">> look" not in off and ">> open_app" in off


def test_custom_instructions_reach_both_prompts(tmp_path):
    Memory(tmp_path).set_instructions("Always call me Captain.")
    a = assistant(tmp_path, "Yes, Captain.")
    a.handle("hello there, how are things")
    assert "Always call me Captain." in a.provider.system
    from skipper.screen.agent import build_system

    assert "Always call me Captain." in build_system(a.cfg, "live", Memory(tmp_path).instructions())


def test_instructions_set_show_and_clear(tmp_path):
    m = Memory(tmp_path)
    assert m.instructions() == ""
    m.set_instructions("  Keep it short.  ")
    assert m.instructions() == "Keep it short."
    m.set_instructions("")
    assert m.instructions() == "" and not m.instructions_path.exists()


def test_memory_reset_forgets_everything_and_keeps_a_copy(tmp_path):
    m = Memory(tmp_path)
    m.remember("likes tea")
    m.remember("lives in Pune")
    assert m.reset() == 2
    assert m.facts() == [] and (tmp_path / "memory.json.bak").exists()
    assert m.reset() == 0


def test_cli_instructions_and_memory(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SKIPPER_HOME", str(tmp_path))
    assert cli.main(["instructions", "Answer", "in", "Marathi"]) == 0
    assert Memory(tmp_path).instructions() == "Answer in Marathi"
    assert cli.main(["instructions"]) == 0 and "Answer in Marathi" in capsys.readouterr().out
    assert cli.main(["instructions", "--clear"]) == 0 and Memory(tmp_path).instructions() == ""
    Memory(tmp_path).remember("likes tea")
    assert cli.main(["memory"]) == 0 and "likes tea" in capsys.readouterr().out
    assert cli.main(["memory", "reset"]) == 0 and Memory(tmp_path).facts() == []


def test_cli_flags_set_the_control_level(tmp_path, monkeypatch):
    monkeypatch.setenv("SKIPPER_HOME", str(tmp_path))
    args = cli.build_parser().parse_args(["--control", "live", "--mouse-speed", "slow", "do", "open", "Notes"])
    cfg = cli._config(args)
    assert (cfg.control, cfg.mouse_speed, args.text) == ("live", "slow", ["open", "Notes"])
    monkeypatch.setenv("SKIPPER_CONTROL", "dry-run")
    assert cli._config(cli.build_parser().parse_args(["look"])).control == "dry-run"


def test_terminal_confirm_says_no_without_a_terminal(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("yes\n"))  # not a tty: never assume yes
    assert cli.ask_in_terminal("Send it?") is False


def test_skipper_never_imports_torch():
    """README installs him without torch (about 540 MB): the speech recogniser lists it but never uses it
    to listen, and neither may SKIPPER."""
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parent.parent / "src" / "skipper"
    users = [str(f.relative_to(src)) for f in src.rglob("*.py")
             if re.search(r"^\s*(import torch|from torch\b)", f.read_text(encoding="utf-8"), re.M)]
    assert users == []
