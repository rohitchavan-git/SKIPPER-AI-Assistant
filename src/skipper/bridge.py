"""The bridge: Claude Code (or another program on this Mac) hands SKIPPER a task.

    Claude Code ──MCP, stdin/stdout──► `skipper mcp` ──~/.skipper/bridge.sock──► the panel (`skipper app`)
                                                                                    │
                       what he said and did, and how it ended ◄────────────────────┘

The task runs in the panel like one you typed, with his own eyes, hands and rules. What is different
(app/controller.py, Controller.bridge):

  - It's off until you turn on "Claude Code can ask him" in his settings. While it's on, any program
    you run on this Mac could hand him a task this way, using his screen and Accessibility permissions;
    each task shows in his panel with the name of the program that sent it.
  - Only you can answer his questions, with the panel's Yes and No (or your voice). The bridge has no
    way to say yes, and a question nobody answers counts as no.
  - He treats the task like something he read but you didn't write: even with Full access he asks
    before sending, posting or sharing.
  - A task needs Live or Full access (with "Points only" he would point for nobody). A question
    about the screen works at any level but off.
  - One task at a time: while he is busy with yours or another, the answer is "busy".
  - Stop stops only a task that came over the bridge, never one of yours.

Wire format, one JSON object per line. The program sends one request:
    {"op": "do" | "look" | "stop" | "status", "task": "...", "from": "Claude Code"}
and the panel answers with any number of {"progress": "..."} lines, then one last line:
    {"result": "done", "said": [...], "did": [...]}   or   {"error": "..."}
The socket is yours alone (mode 0600, and the other end must be your user).
"""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading
from pathlib import Path
from typing import Callable

MAX_LINE = 64 * 1024  # a request is a sentence or two: anything longer is refused
MAX_TASK = 2000  # characters
MAX_FROM = 40
OPS = ("do", "look", "stop", "status")
NOT_RUNNING = "not running"

Handler = Callable[[dict, Callable[[str], bool]], dict]  # (request, progress) -> the last line


def socket_path(home: Path) -> Path:
    return Path(home) / "bridge.sock"


def clean_from(name) -> str:
    """The name of the program that sent a task, safe to show in the panel."""
    text = " ".join(str(name or "").split())[:MAX_FROM]
    return text or "Another program"


def _peer_uid(conn: socket.socket) -> int | None:
    """The user at the other end of a Unix socket (macOS: LOCAL_PEERCRED; Linux: SO_PEERCRED)."""
    try:
        if sys.platform == "darwin":
            data = conn.getsockopt(0, 0x001, 76)  # SOL_LOCAL, LOCAL_PEERCRED: struct xucred
            return struct.unpack_from("II", data)[1]
        if hasattr(socket, "SO_PEERCRED"):
            data = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            return struct.unpack("3i", data)[1]
    except OSError:
        return None
    return None


def _send(conn: socket.socket, obj: dict) -> bool:
    try:
        conn.sendall((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        return True
    except OSError:  # the program went away
        return False


def _read_line(conn: socket.socket, limit: int = MAX_LINE) -> bytes | None:
    buf = b""
    while b"\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
        if len(buf) > limit:
            return None
    line, _, _ = buf.partition(b"\n")
    return line


def parse_request(line: bytes | None) -> dict | str:
    """The request as a dict, or what is wrong with it."""
    if line is None:
        return "too long"
    try:
        req = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return "not JSON"
    if not isinstance(req, dict) or req.get("op") not in OPS:
        return f"op must be one of {', '.join(OPS)}"
    task = req.get("task", "")
    if not isinstance(task, str):
        return "task must be text"
    task = " ".join(task.split())
    if len(task) > MAX_TASK:
        return f"task is longer than {MAX_TASK} characters"
    return {"op": req["op"], "task": task, "from": clean_from(req.get("from"))}


class BridgeServer:
    """In the panel: listens on the socket and hands each request to `handle` (Controller.bridge)."""

    def __init__(self, path: Path, handle: Handler, log: Callable[[str], None] | None = None) -> None:
        self.path = Path(path)
        self.handle = handle
        self.log = log or (lambda line: None)
        self._sock: socket.socket | None = None
        self._closed = threading.Event()

    def start(self) -> str | None:
        """Start listening. Returns what went wrong, or None."""
        if len(os.fsencode(str(self.path))) >= 104:  # sockaddr_un holds 104 bytes on macOS
            return f"the folder is too deep for a socket: {self.path}"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.unlink()  # left over from a SKIPPER that didn't quit cleanly (only one runs: app.lock)
        except FileNotFoundError:
            pass
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old = os.umask(0o077)
        try:
            sock.bind(str(self.path))
        except OSError as e:
            sock.close()
            return str(e)
        finally:
            os.umask(old)
        os.chmod(self.path, 0o600)
        sock.listen(4)
        self._sock = sock
        threading.Thread(target=self._accept, name="skipper-bridge", daemon=True).start()
        return None

    def close(self) -> None:
        self._closed.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
        try:
            self.path.unlink()
        except OSError:
            pass

    def _accept(self) -> None:
        while not self._closed.is_set():
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), name="skipper-bridge-request", daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        with conn:
            uid = _peer_uid(conn)
            if uid is not None and uid != os.getuid():
                self.log(f"bridge: refused a request from user {uid}")
                _send(conn, {"error": "not your SKIPPER"})
                return
            try:
                req = parse_request(_read_line(conn))
            except OSError:
                return
            if isinstance(req, str):
                _send(conn, {"error": req})
                return
            try:
                last = self.handle(req, lambda text: _send(conn, {"progress": text}))
            except Exception as e:  # never leave the program waiting forever
                self.log(f"bridge: {type(e).__name__}: {e}")
                last = {"error": f"{type(e).__name__}: {e}"}
            _send(conn, last)


def call(path: Path, request: dict, on_progress: Callable[[str], None] | None = None,
         connect_timeout: float = 5.0) -> dict:
    """In `skipper mcp`: send one request to the panel and wait for its last line (a task can take minutes)."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(connect_timeout)
    try:
        sock.connect(str(path))
    except (FileNotFoundError, ConnectionRefusedError):
        sock.close()
        return {"error": NOT_RUNNING}
    except OSError as e:
        sock.close()
        return {"error": f"{NOT_RUNNING} ({e})"}
    sock.settimeout(None)
    with sock:
        if not _send(sock, request):
            return {"error": NOT_RUNNING}
        buf = b""
        while True:
            try:
                chunk = sock.recv(65536)
            except OSError as e:
                return {"error": f"the connection to SKIPPER broke ({e})"}
            if not chunk:
                return {"error": "SKIPPER closed the connection before answering"}
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    obj = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, ValueError):
                    continue
                if not isinstance(obj, dict):
                    continue
                if "progress" in obj and len(obj) == 1:
                    if on_progress is not None:
                        on_progress(str(obj["progress"]))
                    continue
                return obj
