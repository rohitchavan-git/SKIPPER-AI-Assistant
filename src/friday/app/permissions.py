"""Which macOS permissions FRIDAY still needs to use your Mac, and asking macOS to show them."""

from __future__ import annotations

import ctypes
import subprocess

from ..screen.agent import ACTING

PANES = {
    "Accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    "Screen Recording": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
    "Microphone": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
}


def owner() -> str:
    """Who the permissions are for: FRIDAY when running as FRIDAY.app, otherwise the terminal."""
    from ..screen import macos
    from .bundle import in_app

    if in_app():
        return "FRIDAY"
    return macos.host_app() or "your terminal app"


def missing(control: str) -> list[str]:  # pragma: no cover - asks macOS
    from ..screen import macos

    if not macos.IS_MAC:
        return []
    need = []
    if (control or "").lower() not in {"off", ""} and not macos.can_record_screen():
        need.append("Screen Recording")
    if (control or "").lower() in ACTING and not macos.can_control():
        need.append("Accessibility")
    return need


def note(control: str, who: str | None = None, need: list[str] | None = None) -> str | None:
    """The line the panel shows at start when something is missing."""
    need = missing(control) if need is None else need
    if not need:
        return None
    who = who or owner()
    return (f"To use your Mac, {who} needs {' and '.join(need)} permission. Open ✨ > Permissions… "
            f"and turn {who} on.")


def request(need: list[str]) -> None:  # pragma: no cover - shows macOS prompts
    """Ask macOS to list FRIDAY in each pane (with its own prompt), then open the first pane."""
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGRequestScreenCaptureAccess.restype = ctypes.c_bool
        if "Screen Recording" in need:
            cg.CGRequestScreenCaptureAccess()
        if "Accessibility" in need:
            import objc
            from Foundation import NSDictionary

            ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
            ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
            ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
            options = NSDictionary.dictionaryWithObject_forKey_(True, "AXTrustedCheckOptionPrompt")
            ax.AXIsProcessTrustedWithOptions(ctypes.c_void_p(objc.pyobjc_id(options)))
    except OSError:
        pass
    first = need[0] if need else "Accessibility"
    subprocess.run(["open", PANES[first]], check=False)
