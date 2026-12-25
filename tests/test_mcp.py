"""`skipper mcp` (mcp.py): SKIPPER as an MCP tool for Claude Code, over stdin and stdout."""

import io
import json
import os
import shlex
import subprocess
import sys
import threading
import time

from test_bridge import home, opens_notes, panel  # noqa: F401  (home is a fixture)

from skipper import __version__
from skipper.bridge import BridgeServer, socket_path
from skipper.config import Config
from skipper.mcp import PROTOCOL_VERSIONS, TOOLS, Server, add_command, describe, setup_help


class Out(io.StringIO):
    def messages(self):
        return [json.loads(line) for line in self.getvalue().splitlines()]


def server(tmp_path, answer=None):
    sent = []

    def send(path, request, on_progress=None):
        sent.append(request)
        if callable(answer):
            return answer(request, on_progress)
        return answer if answer is not None else {"result": "done", "said": ["Done."], "did": []}

    out = Out()
    s = Server(Config(home=tmp_path), out=out, send=send)
    return s, out, sent


def rpc(id_, method, params=None):
    msg = {"jsonrpc": "2.0", "id": id_, "method": method}
    if params is not None:
        msg["params"] = params
    return json.dumps(msg)


def finish(s):
    for t in s.threads:
        t.join(2)


def test_the_handshake(tmp_path):
    s, out, _ = server(tmp_path)
    s.handle_line(rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "claude-code", "version": "2.1"}}))
    s.handle_line(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))
    s.handle_line(rpc(2, "ping"))
    first, pong = out.messages()  # the notification gets no answer
    assert first["id"] == 1 and first["result"]["protocolVersion"] == "2025-06-18"
    assert first["result"]["serverInfo"] == {"name": "skipper", "title": "SKIPPER", "version": __version__}
    assert "tools" in first["result"]["capabilities"]
    assert "cannot answer for them" in first["result"]["instructions"]
    assert pong == {"jsonrpc": "2.0", "id": 2, "result": {}}
    assert s.client == "Claude Code"


def test_an_unknown_protocol_version_gets_the_newest(tmp_path):
    s, out, _ = server(tmp_path)
    s.handle_line(rpc(1, "initialize", {"protocolVersion": "2099-01-01", "clientInfo": {"name": "Some Editor"}}))
    assert out.messages()[0]["result"]["protocolVersion"] == PROTOCOL_VERSIONS[0]
    assert s.client == "Some Editor"


def test_the_tools(tmp_path):
    s, out, _ = server(tmp_path)
    s.handle_line(rpc(1, "tools/list"))
    tools = out.messages()[0]["result"]["tools"]
    assert [t["name"] for t in tools] == ["skipper_do", "skipper_look", "skipper_stop", "skipper_status"]
    assert all(t["inputSchema"]["type"] == "object" for t in tools)
    do = tools[0]
    assert do["inputSchema"]["required"] == ["task"]
    assert "cannot answer for them" in do["description"] and "Submit" in do["description"]
    assert "don't hand him what you may not do yourself" in do["description"]
    assert tools == TOOLS


def test_a_task_goes_to_the_panel_and_comes_back_as_text(tmp_path):
    s, out, sent = server(tmp_path, {"result": "done", "said": ["Opening Notes.", "Done."], "did": ["open_app Notes"]})
    s.client = "Claude Code"
    s.handle_line(rpc(7, "tools/call", {"name": "skipper_do", "arguments": {"task": "open Notes"}}))
    finish(s)
    assert sent == [{"op": "do", "task": "open Notes", "from": "Claude Code"}]
    reply = out.messages()[0]
    assert reply["id"] == 7 and reply["result"]["isError"] is False
    text = reply["result"]["content"][0]["text"]
    assert text.startswith("Result: done. He finished.")
    assert "- Opening Notes." in text and "- open_app Notes" in text


def test_her_progress_comes_while_she_works(tmp_path):
    def answer(request, on_progress):
        on_progress("Opening Notes.")
        on_progress("(open_app Notes)")
        return {"result": "done", "said": ["Opening Notes."], "did": ["open_app Notes"]}

    s, out, _ = server(tmp_path, answer)
    s.handle_line(rpc(3, "tools/call", {"name": "skipper_do", "arguments": {"task": "open Notes"},
                                        "_meta": {"progressToken": "p1"}}))
    finish(s)
    one, two, last = out.messages()
    assert one["method"] == "notifications/progress"
    assert one["params"] == {"progressToken": "p1", "progress": 1, "message": "Opening Notes."}
    assert two["params"]["progress"] == 2
    assert last["id"] == 3


def test_no_progress_token_no_progress(tmp_path):
    def answer(request, on_progress):
        on_progress("Opening Notes.")
        return {"result": "done"}

    s, out, _ = server(tmp_path, answer)
    s.handle_line(rpc(3, "tools/call", {"name": "skipper_do", "arguments": {"task": "open Notes"}}))
    finish(s)
    assert [m.get("id") for m in out.messages()] == [3]


def test_a_look_and_a_status(tmp_path):
    s, out, sent = server(tmp_path, {"result": "ok", "state": "idle", "busy": False, "control": "full", "task": ""})
    s.handle_line(rpc(1, "tools/call", {"name": "skipper_status", "arguments": {}}))
    s.handle_line(rpc(2, "tools/call", {"name": "skipper_look", "arguments": {"question": "what's on screen?"}}))
    finish(s)
    assert {r["op"] for r in sent} == {"status", "look"}
    status = next(m for m in out.messages() if m["id"] == 1)
    assert status["result"]["content"][0]["text"] == "SKIPPER is running and free (now idle). Control: full."


def test_what_each_ending_tells_claude():
    assert describe({"error": "not running"}) == ("The SKIPPER app isn't running. Ask the user to open SKIPPER.", True)
    text, failed = describe({"result": "declined"})
    assert "Don't try another way round it" in text and not failed
    text, failed = describe({"result": "ready for you"})
    assert "stopped before Submit" in text and not failed
    assert describe({"result": "bridge off"})[1] and "Claude Code can ask him" in describe({"result": "bridge off"})[0]
    assert describe({"result": "points only", "control": "guide"})[1]
    assert describe({"result": "busy"})[1]


def test_an_empty_task_is_not_sent(tmp_path):
    s, out, sent = server(tmp_path)
    s.handle_line(rpc(1, "tools/call", {"name": "skipper_do", "arguments": {"task": "   "}}))
    finish(s)
    assert sent == [] and out.messages()[0]["result"]["isError"] is True


def test_mistakes_get_json_rpc_errors(tmp_path):
    s, out, _ = server(tmp_path)
    s.handle_line("{not json")
    s.handle_line(rpc(2, "resources/list"))
    s.handle_line(rpc(3, "tools/call", {"name": "skipper_fly", "arguments": {}}))
    finish(s)
    codes = {m["id"]: m["error"]["code"] for m in out.messages()}
    assert codes == {None: -32700, 2: -32601, 3: -32602}


def test_cancelling_a_call_stops_her_and_gets_no_answer(tmp_path):
    started, release = threading.Event(), threading.Event()

    def answer(request, on_progress):
        if request["op"] == "stop":
            release.set()
            return {"result": "stopped"}
        started.set()
        release.wait(2)
        return {"result": "stopped"}

    s, out, sent = server(tmp_path, answer)
    s.handle_line(rpc(9, "tools/call", {"name": "skipper_do", "arguments": {"task": "long job"}}))
    assert started.wait(2)
    s.handle_line(json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 9}}))
    finish(s)
    time.sleep(0.05)
    assert [r["op"] for r in sent] == ["do", "stop"]
    assert out.messages() == []


def test_when_claude_code_quits_mid_task_she_is_stopped(tmp_path):
    started = threading.Event()

    def answer(request, on_progress):
        if request["op"] == "do":
            started.set()
            time.sleep(0.3)
        return {"result": "stopped"}

    s, out, sent = server(tmp_path, answer)
    stdin = io.StringIO(rpc(1, "tools/call", {"name": "skipper_do", "arguments": {"task": "long job"}}) + "\n")
    original = s.handle_line

    def handle_and_wait(line):
        original(line)
        started.wait(2)

    s.handle_line = handle_and_wait
    assert s.serve(stdin) == 0  # stdin closed: Claude Code has gone
    assert [r["op"] for r in sent] == ["do", "stop"]


def test_typed_in_a_terminal_it_shows_how_to_set_it_up(tmp_path):
    text = setup_help(Config(home=tmp_path))
    assert f"claude mcp add skipper -- {shlex.quote(sys.executable)} -m skipper mcp" in text
    assert shlex.split(add_command())[-3:] == ["-m", "skipper", "mcp"]  # a path with spaces stays one word
    assert shlex.split(add_command())[5] == sys.executable
    assert "Claude Code can ask him" in text and "(It's off now.)" in text


# ---- the real thing: `python -m skipper mcp` as a process, and the panel's socket ----------------


def run_mcp(folder, lines, until_id, timeout=20):
    """Start `skipper mcp` as Claude Code does, send the lines, read until the answer to `until_id`, then
    close its stdin (Claude Code quitting)."""
    env = dict(os.environ, SKIPPER_HOME=str(folder))
    proc = subprocess.Popen([sys.executable, "-m", "skipper", "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, env=env)
    msgs = []
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    try:
        proc.stdin.write("".join(line + "\n" for line in lines))
        proc.stdin.flush()
        for line in proc.stdout:
            msgs.append(json.loads(line))
            if msgs[-1].get("id") == until_id:
                break
        proc.stdin.close()
        proc.wait(timeout)
    finally:
        timer.cancel()
    proc.stderr_text = proc.stderr.read()
    return proc, msgs


HELLO = [rpc(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                               "clientInfo": {"name": "claude-code", "version": "test"}}),
         json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
         rpc(2, "tools/list")]


def test_the_process_answers_when_the_panel_isnt_running(home):  # noqa: F811
    proc, msgs = run_mcp(home, HELLO + [rpc(3, "tools/call", {"name": "skipper_status", "arguments": {}})], 3)
    assert proc.returncode == 0, proc.stderr_text
    by_id = {m["id"]: m for m in msgs}
    assert by_id[1]["result"]["serverInfo"]["name"] == "skipper"
    assert len(by_id[2]["result"]["tools"]) == 4
    assert by_id[3]["result"] == {"content": [{"type": "text", "text": "The SKIPPER app isn't running. Ask the user to "
                                                                       "open SKIPPER."}], "isError": True}


def test_claude_code_to_the_panel_and_back(home, tmp_path):  # noqa: F811
    c, view, made = panel(tmp_path, script=opens_notes)
    bridge = BridgeServer(socket_path(home), c.bridge)
    assert bridge.start() is None
    try:
        call = rpc(3, "tools/call", {"name": "skipper_do", "arguments": {"task": "open Notes"},
                                     "_meta": {"progressToken": 5}})
        proc, msgs = run_mcp(home, HELLO + [call], 3)
    finally:
        bridge.close()
    assert proc.returncode == 0, proc.stderr_text
    progress = [m["params"]["message"] for m in msgs if m.get("method") == "notifications/progress"]
    assert progress == ["Opening Notes.", "(open_app Notes)", "Done."]
    answer = next(m for m in msgs if m.get("id") == 3)["result"]
    assert answer["isError"] is False
    assert answer["content"][0]["text"].startswith("Result: done. He finished.")
    assert made[0].screen_calls == [("open Notes", False, "Claude Code")]
    assert ("you", "Claude Code: open Notes") in view.calls
