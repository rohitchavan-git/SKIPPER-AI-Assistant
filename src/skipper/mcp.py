"""`skipper mcp`: SKIPPER as a tool for Claude Code, an MCP server on stdin and stdout.

Set it up once (`skipper mcp` typed in a terminal prints these steps, with the full path):
  1. In his settings, turn on "Claude Code can ask him".
  2. In Terminal:  claude mcp add skipper -- skipper mcp

Claude Code then has four tools:
    skipper_do(task)        he does it on screen, in his panel, under his own rules
    skipper_look(question)  he looks at the screen and answers
    skipper_stop()          stops the task Claude Code sent (never one of yours)
    skipper_status()        is he running, busy, and at what control level

Each call goes to the running panel over the bridge (bridge.py) and waits for him to finish. What he
says and does comes back as progress while he works, then as the tool's answer. His questions go to you
in the panel: this server has no way to answer them.

The protocol is MCP's JSON-RPC 2.0, one message per line. Only those messages go to stdout.
"""

from __future__ import annotations

import json
import shlex
import sys
import threading
from typing import Callable, TextIO

from . import __version__
from .bridge import NOT_RUNNING, call, clean_from, socket_path
from .config import Config

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")  # newest first
CLIENT_NAMES = {"claude-code": "Claude Code", "claude-ai": "Claude", "claude": "Claude"}
OPS = {"skipper_do": "do", "skipper_look": "look", "skipper_stop": "stop", "skipper_status": "status"}

_RULES = ("He works with his own eyes and hands, in his panel, under his own rules. When something needs a yes "
          "(spending money, sending, accepting terms, security settings, what can't be undone) he asks the user in "
          "his panel: you cannot answer for them, and a question nobody answers counts as no. He never types "
          "passwords, one-time codes, PINs, card or ID numbers, never approves UPI payments or mandates, places "
          "trades, creates accounts or solves CAPTCHAs, and never presses Submit or Apply (he gets it ready and "
          "leaves the last step to the user). Limits your own environment puts on you still apply: don't hand "
          "him what you may not do yourself.")

INSTRUCTIONS = ("SKIPPER is the user's assistant on this Mac: he sees the screen and uses the mouse and keyboard. "
                "Hand him one plain task at a time with skipper_do, or ask about the screen with skipper_look. "
                + _RULES)

TOOLS = [
    {
        "name": "skipper_do",
        "title": "Ask SKIPPER to do a task on this Mac",
        "description": ("Hands one task to SKIPPER, the user's assistant on this Mac, which uses the screen, mouse "
                        "and keyboard. Say it in plain words, as the user would (\"open Notes and start a note "
                        "called Groceries\"). Waits until he has finished, then returns how it ended, what he "
                        "said and what he did. " + _RULES + " Needs the SKIPPER app running, with Live or Full "
                        "access."),
        "inputSchema": {
            "type": "object",
            "properties": {"task": {"type": "string", "description": "The task, in plain words, one at a time."}},
            "required": ["task"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Ask SKIPPER to do a task", "readOnlyHint": False, "destructiveHint": True,
                        "idempotentHint": False, "openWorldHint": True},
    },
    {
        "name": "skipper_look",
        "title": "Ask SKIPPER about the screen",
        "description": ("SKIPPER looks at the user's screen and answers a question about it (\"what does the "
                        "error in the front window say?\"). He doesn't click or type. Needs the SKIPPER app "
                        "running."),
        "inputSchema": {
            "type": "object",
            "properties": {"question": {"type": "string", "description": "What to find out from the screen."}},
            "required": ["question"],
            "additionalProperties": False,
        },
        "annotations": {"title": "Ask SKIPPER about the screen", "readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "skipper_stop",
        "title": "Stop SKIPPER's task",
        "description": "Stops the task you handed SKIPPER. It never stops a task the user gave him.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"title": "Stop SKIPPER's task", "readOnlyHint": False, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "skipper_status",
        "title": "Is SKIPPER ready?",
        "description": "Whether the SKIPPER app is running, busy, and at what control level.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"title": "Is SKIPPER ready?", "readOnlyHint": True, "openWorldHint": False},
    },
]

MEANING = {
    "done": "He finished.",
    "dry run": "Dry run: he only showed what he would do.",
    "declined": "The user said no, or didn't answer in time. Don't try another way round it; ask the user.",
    "ready for you": "He filled it in and stopped before Submit or Apply: the user checks it and submits it.",
    "stopped": "He was stopped.",
    "step limit": "He ran out of steps before finishing.",
    "timeout": "The user didn't follow his steps, or choose between the things he numbered, in time.",
    "needs hands": "The answer needs a click or a scroll first, which his control level doesn't allow.",
    "empty": "The task was empty.",
    "no consent": "The user hasn't agreed to send screenshots to his model.",
    "no screen": "He can't see the screen: SKIPPER needs Screen Recording permission.",
    "no hands": "He can't use the mouse and keyboard: SKIPPER needs Accessibility permission.",
    "provider error": "His model didn't answer.",
    "unavailable": "He can't use the screen right now.",
    "off": "Screen control is off in his settings.",
    "busy": "He's busy with another task. Try again later, or ask the user.",
    "bridge off": ("The user hasn't let Claude Code use SKIPPER. They can turn on \"Claude Code can ask him\" in him "
                   "settings."),
    "screen off": "Screen control is off in his settings.",
    "points only": ("SKIPPER is set to point only, never click. The user can choose Live or Full access in him "
                    "settings."),
    "nothing to stop": "No task from you is running.",
    "error": "Something went wrong in SKIPPER.",
    NOT_RUNNING: "The SKIPPER app isn't running. Ask the user to open SKIPPER.",
}
FAILED = {"busy", "bridge off", "screen off", "points only", "off", "error", "no screen", "no hands", "no consent",
          "provider error", "unavailable", "empty", NOT_RUNNING}


def describe(reply: dict) -> tuple[str, bool]:
    """The tool's answer for Claude Code, and whether it counts as an error."""
    if "error" in reply:
        problem = str(reply["error"])
        if problem.startswith(NOT_RUNNING):
            return MEANING[NOT_RUNNING], True
        return f"{MEANING['error']} ({problem})", True
    result = str(reply.get("result", ""))
    if result == "ok":  # status
        busy = "busy" if reply.get("busy") else "free"
        task = f", working on: {reply['task']}" if reply.get("task") else ""
        return f"SKIPPER is running and {busy} (now {reply.get('state', '?')}{task}). Control: {reply.get('control', '?')}.", False
    lines = [f"Result: {result}. {MEANING.get(result, '')}".rstrip()]
    if reply.get("problem"):
        lines.append(f"Problem: {reply['problem']}")
    if reply.get("said"):
        lines += ["He said:"] + [f"- {s}" for s in reply["said"]]
    if reply.get("did"):
        lines += ["What he did:"] + [f"- {d}" for d in reply["did"]]
    return "\n".join(lines), result in FAILED


def _text(text: str, error: bool = False) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": error}


class Server:
    def __init__(self, cfg: Config, out: TextIO | None = None, send: Callable = call) -> None:
        self.path = socket_path(cfg.home)
        self.out = out or sys.stdout
        self.send = send  # bridge.call, replaced in tests
        self.client = "Another program"
        self._lock = threading.Lock()
        self._running: dict = {}  # tools/call requests waiting on a task: id -> op
        self._cancelled: set = set()
        self.threads: list[threading.Thread] = []

    # ---- writing ------------------------------------------------------------------------

    def write(self, msg: dict) -> None:
        with self._lock:
            try:
                self.out.write(json.dumps(msg) + "\n")
                self.out.flush()
            except (OSError, ValueError):  # Claude Code has gone: nobody to tell
                pass

    def reply(self, id_, result: dict) -> None:
        self.write({"jsonrpc": "2.0", "id": id_, "result": result})

    def fail(self, id_, code: int, message: str) -> None:
        self.write({"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}})

    # ---- reading ------------------------------------------------------------------------

    def serve(self, stdin: TextIO) -> int:
        while True:
            line = stdin.readline()
            if not line:
                break
            if line.strip():
                self.handle_line(line)
        if self._running:  # Claude Code has gone while he works on its task: stop him
            self.send(self.path, {"op": "stop", "task": "", "from": self.client})
        for t in self.threads:  # quick answers (status) still go out
            t.join(2)
        return 0

    def handle_line(self, line: str) -> None:
        try:
            msg = json.loads(line)
        except ValueError:
            self.fail(None, -32700, "Parse error")
            return
        for one in msg if isinstance(msg, list) else [msg]:
            self.handle(one)

    def handle(self, msg) -> None:
        if not isinstance(msg, dict):
            self.fail(None, -32600, "Invalid Request")
            return
        method, id_ = msg.get("method"), msg.get("id")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if not isinstance(method, str):
            return  # a response: this server never asks Claude Code anything
        if "id" not in msg:  # a notification: never answered
            if method == "notifications/cancelled":
                self._cancel(params.get("requestId"))
            return
        if method == "initialize":
            self.reply(id_, self._initialize(params))
        elif method == "ping":
            self.reply(id_, {})
        elif method == "tools/list":
            self.reply(id_, {"tools": TOOLS})
        elif method == "tools/call":
            t = threading.Thread(target=self._call, args=(id_, params), name="skipper-mcp-call", daemon=True)
            self.threads.append(t)
            t.start()  # a task takes a while: skipper_stop and pings are answered meanwhile
        else:
            self.fail(id_, -32601, f"Method not found: {method}")

    def _initialize(self, params: dict) -> dict:
        asked = params.get("protocolVersion")
        info = params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
        name = str(info.get("name") or "")
        self.client = CLIENT_NAMES.get(name.lower()) or clean_from(name)
        return {
            "protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "skipper", "title": "SKIPPER", "version": __version__},
            "instructions": INSTRUCTIONS,
        }

    def _cancel(self, request_id) -> None:
        if request_id in self._running:
            self._cancelled.add(request_id)
            threading.Thread(target=self.send, args=(self.path, {"op": "stop", "task": "", "from": self.client}),
                             daemon=True).start()

    def _call(self, id_, params: dict) -> None:
        name = params.get("name")
        op = OPS.get(name)
        if op is None:
            self.fail(id_, -32602, f"Unknown tool: {name}")
            return
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        words = args.get("task" if op == "do" else "question", "") if op in {"do", "look"} else ""
        if op in {"do", "look"} and (not isinstance(words, str) or not words.strip()):
            self.reply(id_, _text(f"Give SKIPPER the {'task' if op == 'do' else 'question'} in plain words.", True))
            return
        meta = params.get("_meta") if isinstance(params.get("_meta"), dict) else {}
        token = meta.get("progressToken")
        count = [0]

        def progress(text: str) -> None:
            if token is None:
                return
            count[0] += 1
            self.write({"jsonrpc": "2.0", "method": "notifications/progress",
                        "params": {"progressToken": token, "progress": count[0], "message": text}})

        if op in {"do", "look"}:
            self._running[id_] = op
        try:
            answer = self.send(self.path, {"op": op, "task": words, "from": self.client}, progress)
        finally:
            self._running.pop(id_, None)
        if id_ in self._cancelled:  # Claude Code no longer wants the answer
            self._cancelled.discard(id_)
            return
        text, failed = describe(answer)
        self.reply(id_, _text(text, failed))


def add_command() -> str:
    """The line that adds him to Claude Code, with this Python's full path (quoted: it may have spaces)."""
    return f"claude mcp add skipper -- {shlex.quote(sys.executable)} -m skipper mcp"


def setup_help(cfg: Config) -> str:
    on = (cfg.bridge or "off").lower() == "on"
    return "\n".join([
        "SKIPPER as a tool for Claude Code (an MCP server). Claude Code starts this itself; set it up once:",
        "",
        "  1. In his settings (his menu bar icon > Settings…), turn on \"Claude Code can ask him\"."
        + ("  (It's on.)" if on else "  (It's off now.)"),
        "  2. Add him to Claude Code, in Terminal:",
        f"       {add_command()}",
        "     (add --scope user to have him in every project)",
        "     Added him as friday before 0.15? Take that one away first: claude mcp remove friday",
        "",
        "Then ask Claude Code, for example: \"ask SKIPPER to open Notes and start a note called Groceries\".",
        "Each task shows in his panel, and only you can answer his questions there.",
    ])


def run(cfg: Config) -> int:
    if sys.stdin.isatty():  # a person typed `skipper mcp`: show how to set it up
        print(setup_help(cfg))
        return 0
    out = sys.stdout
    sys.stdout = sys.stderr  # stdout carries only MCP messages: a stray print must not break them
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    return Server(cfg, out=out).serve(sys.stdin)
