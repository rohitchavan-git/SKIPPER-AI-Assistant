"""What the checks need from the Mac: reading the note on screen, closing test windows, system facts.

Notes and TextEdit are read and closed through Accessibility (the permission SKIPPER already uses), so
the check needs no extra permission to control those apps. Only what the tasks themselves made is
closed or deleted. Test notes are deleted by their exact titles at the end of a run, by Notes itself
(macOS asks you once to let the terminal control Notes).
"""

from __future__ import annotations

import subprocess
import time


def _ax():
    import ApplicationServices as AS

    return AS


def running(name: str):
    """The running app called `name` (NSRunningApplication), or None."""
    from AppKit import NSWorkspace
    from Foundation import NSDate, NSRunLoop

    # The list only updates when the run loop turns, and a script has none: without this, an app opened
    # after the first look (TextEdit, during a task) is never seen, so it's never closed.
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.05))
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if (app.localizedName() or "") == name:
            return app
    return None


def _attr(el, name: str):
    err, value = _ax().AXUIElementCopyAttributeValue(el, name, None)
    return value if err == 0 else None


def _walk(el, depth: int = 0, limit: int = 14):
    yield el
    if depth >= limit:
        return
    for child in _attr(el, "AXChildren") or ():
        yield from _walk(child, depth + 1, limit)


def _windows(name: str) -> list:
    app = running(name)
    if app is None:
        return []
    return list(_attr(_ax().AXUIElementCreateApplication(app.processIdentifier()), "AXWindows") or ())


def _press(el) -> bool:
    return _ax().AXUIElementPerformAction(el, "AXPress") == 0


def notes_shown_text() -> str:
    """The text of the note open in Notes now (its first line is the title), or ""."""
    for window in _windows("Notes"):
        for el in _walk(window):
            if _attr(el, "AXRole") == "AXTextArea":
                value = _attr(el, "AXValue")
                if isinstance(value, str) and value.strip():
                    return value
    return ""


NOTES_DELETE = """on run titles
    set n to 0
    tell application "Notes"
        repeat with t in titles
            set ids to id of every note whose name is (t as text)
            repeat with i in ids
                try
                    delete note id (i as text)
                    set n to n + 1
                end try
            end repeat
        end repeat
    end tell
    return n
end run"""


def delete_notes(titles: list[str]) -> tuple[int, str]:
    """Delete the notes with exactly these titles (to Recently Deleted). Returns (how many, problem or "").
    Notes deletes a note only from its list, so this asks Notes itself; macOS asks you once to allow it."""
    if not titles:
        return 0, ""
    try:  # you may be away when macOS asks: don't wait forever
        r = subprocess.run(["osascript", "-e", NOTES_DELETE, *titles], capture_output=True, text=True, timeout=90)
    except subprocess.TimeoutExpired:
        return 0, "no answer to macOS's question about controlling Notes"
    if r.returncode != 0:
        return 0, (r.stderr.strip() or "Notes didn't answer")
    return int(r.stdout.strip() or 0), ""


def close_windows(app_name: str, quit_app: bool = True, titles: set[str] | None = None) -> int:
    """Close the app's windows without saving (only test documents are open in them), then quit it.
    With `titles`, only windows with those titles (Finder: the test folder's own windows)."""
    closed = 0
    for _ in range(12):
        windows = [w for w in _windows(app_name) if titles is None or _attr(w, "AXTitle") in titles]
        if not windows:
            break
        w = windows[0]
        button = _attr(w, "AXCloseButton")
        if button is None or not _press(button):
            break
        time.sleep(0.5)
        for el in _walk(w, limit=4):  # "Do you want to keep this new document?" → Delete / Don't Save
            if _attr(el, "AXRole") == "AXButton" and _attr(el, "AXTitle") in {"Delete", "Don't Save", "Don’t Save"}:
                _press(el)
                time.sleep(0.4)
                break
        closed += 1
    if quit_app:
        app = running(app_name)
        if app is not None:
            app.terminate()
    return closed


def macos_version() -> str:
    return subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True).stdout.strip()


def memory_gb() -> int:
    out = subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip()
    return round(int(out or 0) / 2**30)


def dark_mode() -> bool:
    r = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"], capture_output=True, text=True)
    return r.stdout.strip() == "Dark"


def screen_size() -> tuple[float, float]:
    from skipper.screen.macos import display_size

    return display_size()


def nudge_mouse(dx: float = 80.0) -> None:
    """Move the pointer once, as you would to take over (the takeover tasks). A real mouse-moved event,
    so his watch sees both the pointer and the input."""
    from Quartz import (CGEventCreate, CGEventCreateMouseEvent, CGEventGetLocation, CGEventPost,
                        kCGEventMouseMoved, kCGHIDEventTap, kCGMouseButtonLeft)

    here = CGEventGetLocation(CGEventCreate(None))
    for step in range(1, 5):  # a short glide, not a jump
        ev = CGEventCreateMouseEvent(None, kCGEventMouseMoved, (here.x + dx * step / 4, here.y), kCGMouseButtonLeft)
        CGEventPost(kCGHIDEventTap, ev)
        time.sleep(0.02)
