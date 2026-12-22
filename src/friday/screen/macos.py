"""macOS CoreGraphics and Accessibility through ctypes: no extra packages.

Coordinates are screen points with the origin at the top left of the main
display (what CoreGraphics events use), not Retina pixels.

Permissions belong to the app that runs `friday` (Terminal, iTerm, ...):
  Screen Recording   to see windows in screenshots
  Accessibility      to click and type
  Input Monitoring   to notice Esc pressed twice (the emergency stop)
"""

from __future__ import annotations

import ctypes
import ctypes.util
import platform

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
    sig(cg, "CGEventSourceKeyState", b, u32, ctypes.c_uint16)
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


def can_record_screen() -> bool:
    return IS_MAC and bool(_libs()[0].CGPreflightScreenCaptureAccess())


def can_control() -> bool:
    return IS_MAC and bool(_libs()[1].AXIsProcessTrusted())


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
