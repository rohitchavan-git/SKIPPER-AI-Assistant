"""macOS CoreGraphics and Accessibility through ctypes: no extra packages.

Coordinates are screen points with the origin at the top left of the main
display (what CoreGraphics events use), not Retina pixels.

Permissions belong to the app that runs `skipper` (Terminal, iTerm, ...):
  Screen Recording   to see windows in screenshots
  Accessibility      to click and type
  Input Monitoring   to notice Esc pressed twice from a terminal (SKIPPER.app holds Esc as a hotkey instead)
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import platform
import re
import subprocess

IS_MAC = platform.system() == "Darwin"


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


class CGSize(ctypes.Structure):
    _fields_ = [("width", ctypes.c_double), ("height", ctypes.c_double)]


class CGRect(ctypes.Structure):
    _fields_ = [("origin", CGPoint), ("size", CGSize)]


# Event types, buttons and fields (CGEventTypes.h)
MOUSE_MOVED = 5
LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP = 1, 2, 3, 4
LEFT_DRAGGED, RIGHT_DRAGGED = 6, 7
BUTTON_LEFT, BUTTON_RIGHT = 0, 1
FIELD_CLICK_STATE = 1
HID_EVENT_TAP = 0
SCROLL_UNIT_LINE = 1
STATE_HID_SYSTEM = 1
KEY_ESCAPE = 53

_cg = None
_ax = None
_cf = None


def _libs():
    global _cg, _ax, _cf
    if _cg is not None:
        return _cg, _ax, _cf
    if not IS_MAC:
        raise OSError("CoreGraphics is only on macOS")
    cg = ctypes.CDLL(ctypes.util.find_library("CoreGraphics"))
    ax = ctypes.CDLL(ctypes.util.find_library("ApplicationServices"))
    cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
    vp, u32, i32, b = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int32, ctypes.c_bool

    def sig(lib, name, res, *args):
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, list(args)

    sig(cg, "CGMainDisplayID", u32)
    sig(cg, "CGDisplayBounds", CGRect, u32)
    sig(cg, "CGEventCreate", vp, vp)
    sig(cg, "CGEventGetLocation", CGPoint, vp)
    sig(cg, "CGEventCreateMouseEvent", vp, vp, u32, CGPoint, u32)
    sig(cg, "CGEventSetIntegerValueField", None, vp, u32, ctypes.c_int64)
    sig(cg, "CGEventCreateKeyboardEvent", vp, vp, ctypes.c_uint16, b)
    sig(cg, "CGEventSetFlags", None, vp, ctypes.c_uint64)
    sig(cg, "CGEventKeyboardSetUnicodeString", None, vp, ctypes.c_ulong, ctypes.POINTER(ctypes.c_uint16))
    sig(cg, "CGEventCreateScrollWheelEvent2", vp, vp, u32, u32, i32, i32, i32)
    sig(cg, "CGEventPost", None, u32, vp)
    sig(cg, "CGEventPostToPid", None, i32, vp)
    sig(cg, "CGEventSourceKeyState", b, u32, ctypes.c_uint16)
    sig(cg, "CGEventSourceSecondsSinceLastEventType", ctypes.c_double, u32, u32)
    sig(cg, "CGPreflightScreenCaptureAccess", b)
    sig(cg, "CGRequestScreenCaptureAccess", b)
    sig(cg, "CGPreflightListenEventAccess", b)
    sig(cg, "CGRequestListenEventAccess", b)
    sig(ax, "AXIsProcessTrusted", b)
    sig(cf, "CFRelease", None, vp)
    _cg, _ax, _cf = cg, ax, cf
    return cg, ax, cf


def display_size() -> tuple[float, float]:
    """Main display size in points (1440x900 on a Retina 2880x1800 panel)."""
    cg, _, _ = _libs()
    r = cg.CGDisplayBounds(cg.CGMainDisplayID())
    return r.size.width, r.size.height


def cursor() -> tuple[float, float]:
    cg, _, cf = _libs()
    e = cg.CGEventCreate(None)
    try:
        p = cg.CGEventGetLocation(e)
        return p.x, p.y
    finally:
        cf.CFRelease(e)


def post(event) -> None:
    cg, _, cf = _libs()
    if not event:
        raise OSError("macOS refused to create the input event")
    try:
        cg.CGEventPost(HID_EVENT_TAP, event)
    finally:
        cf.CFRelease(event)


def post_to(pid: int, event) -> None:
    """Straight to one app, whatever has the keyboard (his keys, while you type to him in the bar)."""
    cg, _, cf = _libs()
    if not event:
        raise OSError("macOS refused to create the input event")
    try:
        cg.CGEventPostToPid(int(pid), event)
    finally:
        cf.CFRelease(event)


def mouse_event(kind: int, x: float, y: float, button: int = BUTTON_LEFT, clicks: int = 0):
    cg, _, _ = _libs()
    e = cg.CGEventCreateMouseEvent(None, kind, CGPoint(x, y), button)
    if e and clicks:
        cg.CGEventSetIntegerValueField(e, FIELD_CLICK_STATE, clicks)
    return e


def key_event(code: int, down: bool, flags: int = 0, text: str = ""):
    cg, _, _ = _libs()
    e = cg.CGEventCreateKeyboardEvent(None, code, down)
    if not e:
        return e
    cg.CGEventSetFlags(e, flags)
    if text:
        units = text.encode("utf-16-le")
        n = len(units) // 2
        buf = (ctypes.c_uint16 * n).from_buffer_copy(units)
        cg.CGEventKeyboardSetUnicodeString(e, n, buf)
    return e


def scroll_event(dy: int, dx: int = 0):
    cg, _, _ = _libs()
    return cg.CGEventCreateScrollWheelEvent2(None, SCROLL_UNIT_LINE, 2, dy, dx, 0)


def key_down(code: int) -> bool:
    """Is this key held right now? Needs Input Monitoring; without it, always False."""
    cg, _, _ = _libs()
    return bool(cg.CGEventSourceKeyState(STATE_HID_SYSTEM, code))


def _out(args: list[str]) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def front_app() -> str:
    """The app in front, where keys and typing go ("" if unknown)."""
    if not IS_MAC:
        return ""
    asn = _out(["lsappinfo", "front"]).strip()
    if not asn:
        return ""
    m = re.match(r'\s*"([^"]+)"', _out(["lsappinfo", "info", "-only", "name", asn]))
    return m.group(1) if m else ""


def front_pid() -> int:
    """The process id of the app in front, read live (0 if unknown). Works even when that app is too
    busy to answer Accessibility, which Electron apps (Claude, Slack, VS Code) sometimes are."""
    if not IS_MAC:
        return 0
    asn = _out(["lsappinfo", "front"]).strip()
    m = re.search(r"pid\s*=\s*(\d+)", _out(["lsappinfo", "info", "-only", "pid", asn])) if asn else None
    return int(m.group(1)) if m else 0


def app_from_ps(table: str, pid: int) -> str:
    """The outermost app among a process's parents, from `ps -A -o pid=,ppid=,comm=` output.

    That is the app `skipper` was started from: Terminal, iTerm, Claude, Visual Studio Code ...
    Bundles inside a framework (Python.app) and helper bundles inside an app don't count.
    """
    parent: dict[int, int] = {}
    path: dict[int, str] = {}
    for line in table.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            parent[int(parts[0])], path[int(parts[0])] = int(parts[1]), parts[2]
    found, seen = "", set()
    while pid in parent and pid not in seen and pid > 1:
        seen.add(pid)
        m = re.search(r"/([^/]+)\.app/", path[pid])  # the leftmost bundle: the app, not a helper inside it
        if m and ".framework/" not in path[pid][:m.start()]:
            found = m.group(1)  # keep climbing: the last one found is the outermost
        pid = parent[pid]
    return found


def host_app() -> str:
    """The app this process was started from ("" if none, say under tmux or launchd)."""
    return app_from_ps(_out(["ps", "-A", "-o", "pid=,ppid=,comm="]), os.getpid()) if IS_MAC else ""


def can_record_screen() -> bool:
    return IS_MAC and bool(_libs()[0].CGPreflightScreenCaptureAccess())


def can_control() -> bool:
    return IS_MAC and bool(_libs()[1].AXIsProcessTrusted())


EVENT_KEY_DOWN = 10
ANY_INPUT = 0xFFFFFFFF  # kCGAnyInputEventType


def seconds_since(kind: int = ANY_INPUT) -> float:
    """How long since the keyboard or mouse (kind: EVENT_KEY_DOWN for keys only) was last used, in seconds."""
    return float(_libs()[0].CGEventSourceSecondsSinceLastEventType(STATE_HID_SYSTEM, kind))


def can_listen_keys() -> bool:
    return IS_MAC and bool(_libs()[0].CGPreflightListenEventAccess())


def ask_screen_recording() -> None:
    """Show macOS's own Screen Recording prompt (once; after that, System Settings)."""
    _libs()[0].CGRequestScreenCaptureAccess()


def ask_input_monitoring() -> None:
    _libs()[0].CGRequestListenEventAccess()


PRIVACY_PANES = {
    "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "input": "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent",
}
