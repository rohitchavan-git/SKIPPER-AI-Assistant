"""The bridge (bridge.py): Claude Code hands the panel a task. Only you answer his questions, he treats
the task as something he read, it needs Live or Full access, and it is off until you turn it on."""

import shutil
import stat
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_agent import act, make, step
from test_app import FakeSpeaker, FakeView

from skipper.app.controller import Controller
from skipper.app.settings import BRIDGE, SETTINGS
from skipper.assistant import Assistant
from skipper.bridge import BridgeServer, call, clean_from, parse_request, socket_path
from skipper.config import Config
from skipper.screen.agent import outside_rule


@pytest.fixture
def home():
    """A short folder: a Unix socket's path must fit in 104 bytes, and pytest's tmp_path can be longer."""
    path = Path(tempfile.mkdtemp(prefix="fb-", dir="/tmp"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


# ---- the socket ---------------------------------------------------------------------------


def test_a_request_and_its_progress_go_over_the_socket(home):
    seen = []

    def handle(req, progress):
        seen.append(req)
        assert progress("Opening Notes.")
        assert progress("(open_app Notes)")
        return {"result": "done", "said": ["Opening Notes."]}

    server = BridgeServer(socket_path(home), handle)
    assert server.start() is None
    try:
        got = []
        last = call(socket_path(home), {"op": "do", "task": "  open   Notes ", "from": "Claude Code"}, got.append)
    finally:
        server.close()
    assert seen == [{"op": "do", "task": "open Notes", "from": "Claude Code"}]
    assert got == ["Opening Notes.", "(open_app Notes)"]
    assert last == {"result": "done", "said": ["Opening Notes."]}
    assert not socket_path(home).exists()  # closing removes it


def test_the_socket_is_yours_alone(home):
    server = BridgeServer(socket_path(home), lambda req, progress: {"result": "ok"})
    assert server.start() is None
    try:
        mode = stat.S_IMODE(socket_path(home).stat().st_mode)
    finally:
        server.close()
    assert mode == 0o600


def test_a_stale_socket_from_a_crash_is_replaced(home):
    socket_path(home).write_text("left over")
    server = BridgeServer(socket_path(home), lambda req, progress: {"result": "ok"})
    assert server.start() is None
    try:
        assert call(socket_path(home), {"op": "status"}) == {"result": "ok"}
    finally:
        server.close()


def test_no_panel_means_not_running(home):
    assert call(socket_path(home), {"op": "status"}) == {"error": "not running"}


def test_a_folder_too_deep_for_a_socket_is_reported_not_crashed(home):
    deep = home / ("x" * 120)
    assert "too deep" in BridgeServer(socket_path(deep), lambda r, p: {}).start()


def test_bad_requests_are_refused():
    assert "op must be" in parse_request(b'{"op": "answer", "yes": true}')  # nothing says yes over the bridge
    assert parse_request(b"not json") == "not JSON"
    assert parse_request(None) == "too long"
    assert "longer than" in parse_request(('{"op": "do", "task": "' + "a" * 2001 + '"}').encode())
    assert parse_request(b'{"op": "do", "task": 5}') == "task must be text"


def test_the_senders_name_is_cleaned_for_the_panel():
    assert clean_from("Claude\nCode") == "Claude Code"
    assert clean_from("") == "Another program"
    assert len(clean_from("x" * 500)) == 40


def test_a_handler_that_breaks_still_answers(home):
    def handle(req, progress):
        raise RuntimeError("boom")

    server = BridgeServer(socket_path(home), handle)
    server.start()
    try:
        assert "boom" in call(socket_path(home), {"op": "status"})["error"]
    finally:
        server.close()


# ---- the panel: Controller.bridge -------------------------------------------------------------


class BridgeAssistant:
    """Runs `script(assistant, task, look)` as the screen task."""

    def __init__(self, cfg, console, script, gate=None):
        self.cfg, self.out, self.script, self.gate = cfg, console, script, gate
        self.speaker = FakeSpeaker()
        self.history = []
        self.screen_calls = []
        self.handled = []
        self._agent = SimpleNamespace(stop=threading.Event(), take_told=lambda: [])

    def handle(self, text, language="", opened=""):  # a request you typed
        self.handled.append(text)
        if self.gate:
            self.gate.wait(2)
        return True

    def on_screen(self, task, look=False, outside=""):
        self.screen_calls.append((task, look, outside))
        self.on_screen_change(True)
        try:
            return self.script(self, task, look)
        finally:
            self.on_screen_change(False)


def opens_notes(a, task, look):
    a.out.her("Opening Notes.")
    a.out.act("open_app Notes")
    a.out.her("Done.")
    return "done"


def panel(tmp_path, script=opens_notes, bridge="on", control="full", gate=None):
    view = FakeView()
    made = []

    def make_assistant(cfg, console):
        made.append(BridgeAssistant(cfg, console, script, gate))
        return made[-1]

    c = Controller(Config(home=tmp_path, bridge=bridge, control=control), view, make_assistant=make_assistant)
    return c, view, made


def test_it_is_off_until_you_turn_it_on(tmp_path):
    assert Config(home=tmp_path).bridge == "off"
    assert BRIDGE in SETTINGS and BRIDGE.label_for("off") == "Off"
    c, view, made = panel(tmp_path, bridge="off")
    assert c.bridge({"op": "do", "task": "open Notes", "from": "Claude Code"}) == {"result": "bridge off"}
    assert c.bridge({"op": "status"}) == {"result": "bridge off"}
    assert made == [] and view.calls == []


def test_a_task_runs_in_the_panel_and_reports_back(tmp_path):
    c, view, made = panel(tmp_path)
    progress = []
    last = c.bridge({"op": "do", "task": "open Notes", "from": "Claude Code"},
                    lambda line: progress.append(line) or True)
    assert last == {"result": "done", "said": ["Opening Notes.", "Done."], "did": ["open_app Notes"]}
    assert progress == ["Opening Notes.", "(open_app Notes)", "Done."]
    assert made[0].screen_calls == [("open Notes", False, "Claude Code")]  # he knows who sent it
    assert ("you", "Claude Code: open Notes") in view.calls  # you see who sent it
    assert c.state == "idle" and made[0].out.tap is None


def test_a_task_needs_live_or_full_access(tmp_path):
    c, view, made = panel(tmp_path, control="guide")
    assert c.bridge({"op": "do", "task": "open Notes", "from": "Claude Code"}) == {"result": "points only",
                                                                                   "control": "guide"}
    assert made == []
    assert c.bridge({"op": "look", "task": "what's on screen?", "from": "Claude Code"})["result"] == "done"
    assert made[0].screen_calls == [("what's on screen?", True, "Claude Code")]
    c2, *_ = panel(tmp_path, control="off")
    assert c2.bridge({"op": "look", "task": "what's on screen?"}) == {"result": "screen off"}


def test_only_you_can_answer_her_question(tmp_path):
    def asks(a, task, look):
        a.out.her("Send it?")
        return "done" if a.confirm("Send it?") else "declined"

    c, view, made = panel(tmp_path, script=asks)
    last = {}
    t = threading.Thread(target=lambda: last.update(c.bridge({"op": "do", "task": "send it", "from": "Claude Code"})))
    t.start()
    assert view.asked.wait(2)
    assert c.bridge({"op": "answer", "task": "yes", "from": "Claude Code"}) == {"error": "unknown op 'answer'"}
    assert c.state == "asking"  # still waiting for you
    c.answer(True)  # the panel's Yes
    t.join(2)
    assert last["result"] == "done" and last["said"] == ["Send it?"]


def test_busy_with_your_task_means_busy(tmp_path):
    gate = threading.Event()
    c, view, made = panel(tmp_path, gate=gate)
    assert c.submit("tidy my desktop")
    assert c.bridge({"op": "do", "task": "open Notes", "from": "Claude Code"}) == {"result": "busy"}
    assert c.bridge({"op": "stop", "from": "Claude Code"}) == {"result": "nothing to stop"}  # never yours
    gate.set()
    c.wait(2)
    assert made[0].handled == ["tidy my desktop"] and made[0].screen_calls == []


def waits_to_be_stopped(a, task, look):
    a.out.her("Working on it.")
    return "stopped" if a._agent.stop.wait(2) else "done"


def test_stop_stops_the_task_it_sent(tmp_path):
    c, view, made = panel(tmp_path, script=waits_to_be_stopped)
    last = {}
    t = threading.Thread(target=lambda: last.update(c.bridge({"op": "do", "task": "long job", "from": "Claude Code"})))
    t.start()
    for _ in range(200):
        if made and made[0].screen_calls:
            break
        threading.Event().wait(0.01)
    status = c.bridge({"op": "status"})
    assert status["busy"] and status["task"] == "long job"
    assert c.bridge({"op": "stop", "from": "Claude Code"}) == {"result": "stopped"}
    t.join(2)
    assert last["result"] == "stopped"
    assert ("note", "Claude Code stopped him.") in view.calls


def test_when_the_program_goes_away_she_stops(tmp_path):
    c, view, made = panel(tmp_path, script=waits_to_be_stopped)
    last = c.bridge({"op": "do", "task": "long job", "from": "Claude Code"}, lambda line: False)
    assert last["result"] == "stopped"
    assert any("has gone" in text for kind, text in view.calls if kind == "note")


# ---- the assistant and the screen agent -------------------------------------------------------


class FakeAgent:
    def __init__(self):
        self.outside_seen = []
        self.outside = ""

    def run(self, task, look=False, language=""):
        self.outside_seen.append(self.outside)
        return "done"


class Quiet:
    def __getattr__(self, name):
        return lambda *a, **k: None


def test_the_assistant_passes_the_sender_on_and_remembers_the_task(tmp_path):
    a = Assistant(Config(home=tmp_path, control="full"), provider=None, speaker=Quiet(), memory=Quiet(), out=Quiet())
    a._agent = FakeAgent()
    assert a.on_screen("open Notes", outside="Claude Code") == "done"
    assert a._agent.outside_seen == ["Claude Code"] and a._agent.outside == ""  # only for that task
    assert a.history[0] == {"role": "user", "content": "(Claude Code asked you) open Notes"}
    a.on_screen("open Mail")
    assert a._agent.outside_seen[-1] == "" and len(a.history) == 2  # your own task: as before


def test_a_task_from_claude_code_asks_before_sending_even_with_full_access(tmp_path):
    steps = [step("Sending it.", [act("keys", text="cmd+shift+d")])]
    agent, brain, said, logged, asked, _ = make(tmp_path, steps, control="full", consent=False, answers=[False])
    agent.hands.front = "Notes"
    agent.outside = "Claude Code"
    assert agent.run("send the draft") == "declined"
    # the question says it can't be taken back, and who asked for the task (#1)
    assert asked == ["Pressing cmd+shift+d will send the email. Go ahead? That can't be taken back. "
                     "Claude Code asked for this, not you."]
    assert agent.hands.calls == []
    assert outside_rule("Claude Code") in brain.calls[0]["system"]
    assert any("Claude Code sent this task" in line for line in logged)


def test_your_own_task_says_nothing_about_who_asked(tmp_path):
    steps = [step("Sending it.", [act("keys", text="cmd+shift+d")])]
    agent, brain, said, logged, asked, _ = make(tmp_path, steps, control="full", consent=False)
    agent.hands.front = "Notes"
    agent.run("send the draft")
    assert asked == ["Pressing cmd+shift+d will send the email. Go ahead? That can't be taken back."]
    assert "sent by" not in brain.calls[0]["system"]
