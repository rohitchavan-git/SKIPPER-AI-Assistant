"""Which macOS permissions SKIPPER needs, whether each one is on, and the guided way to turn them on.

macOS never lets an app switch these on by itself: you do it in System Settings, with your password or
Touch ID. What SKIPPER can do is ask macOS to list him there, open the right page, say what to do on it,
notice the moment it's on, and go on to the next one. That is `Setup`; the window is permission_window.py.

macOS 27 renamed the switch his clicking and typing needs, then moved it: Accessibility up to macOS 26,
"Device Control and Data Access" in 27.0 to 27.2, and "System & App Protection Override" from 27.3
(Accessibility there is only for assistive apps). `permissions_for` names it as your Mac does.
"""

from __future__ import annotations

import ctypes
import functools
import platform
import shlex
import subprocess
from dataclasses import dataclass
from typing import Callable

from ..screen.agent import ACTING

SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_{}"
PRIVACY_URL = "x-apple.systempreferences:com.apple.preference.security"  # Privacy & Security itself
LOOKING = {"guide", "dry-run", "live", "full"}  # the levels where he looks at the screen


@dataclass(frozen=True)
class Permission:
    key: str
    name: str  # as System Settings calls it
    page: str  # the Privacy_ page in System Settings
    why: str
    how: str  # what to do on that page; {who} is SKIPPER, or your terminal app
    modes: frozenset[str]  # the control levels that need it
    restart: bool = False  # macOS only applies it once SKIPPER has restarted
    optional: bool = False  # nice to have; he works without it

    @property
    def url(self) -> str:
        return SETTINGS_URL.format(self.page) if self.page else PRIVACY_URL

    def needed(self, control: str) -> bool:
        return (control or "").lower() in self.modes


PERMISSIONS = (
    Permission("screen", "Screen Recording", "ScreenCapture", "so he can see your screen",
               "Turn on {who}. When macOS offers Quit & Reopen, choose it.", frozenset(LOOKING), restart=True),
    Permission("accessibility", "Accessibility", "Accessibility", "so he can click and type for you",
               "Turn on {who}. Already on and still not working? Use Reset below.", frozenset(ACTING)),
    Permission("input", "Input Monitoring", "ListenEvent",
               "only so Esc twice also stops him while he waits for you to finish (it works without it "
               "while he acts)", "Turn on {who}, then choose Quit & Reopen.", frozenset(ACTING), restart=True,
               optional=True),
    Permission("microphone", "Microphone", "Microphone", "so he hears you when you talk",
               "Turn on {who}.", frozenset(LOOKING | {"off"}), optional=True),
)
BY_KEY = {p.key: p for p in PERMISSIONS}
FULL_DISK_URL = SETTINGS_URL.format("AllFiles")


def macos_version(text: str | None = None) -> tuple[int, int]:
    """This Mac's macOS as (major, minor): (27, 2) for 27.2.1. (0, 0) if unknown."""
    text = platform.mac_ver()[0] if text is None else text
    parts = (text.split(".") + ["0", "0"])[:2]
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0


def control_permission(version: tuple[int, int] | None = None) -> Permission:
    """The switch for clicking and typing, as this macOS names it and where it keeps it."""
    version = macos_version() if version is None else version
    base = BY_KEY["accessibility"]
    if version >= (27, 3):  # its own section, with warnings to confirm; not yet checked on a real 27.3
        return Permission(
            base.key, "System & App Protection Override", "", base.why,
            "Under System & App Protection Override, click +, choose {who} in Applications, then choose "
            "Override System Protections and click OK on each warning.", base.modes)
    if version >= (27, 0):
        return Permission(base.key, "Device Control and Data Access", base.page, base.why, base.how, base.modes)
    return base


def permissions_for(version: tuple[int, int] | None = None) -> tuple[Permission, ...]:
    """PERMISSIONS, named as this macOS names them."""
    control = control_permission(version)
    return tuple(control if p.key == control.key else p for p in PERMISSIONS)


def owner() -> str:
    """Who the permissions are for: SKIPPER when running as SKIPPER.app, otherwise the terminal."""
    from ..screen import macos
    from .bundle import in_app

    if in_app():
        return "SKIPPER"
    return macos.host_app() or "your terminal app"


# ---- asking macOS -------------------------------------------------------------------------------

_MIC_UNASKED, _MIC_ALLOWED = 0, 3  # AVAuthorizationStatus


@functools.cache
def _capture_device():  # pragma: no cover - asks macOS
    import objc

    objc.loadBundle("AVFoundation", {}, bundle_path="/System/Library/Frameworks/AVFoundation.framework",
                    scan_classes=False)
    objc.registerMetaDataForSelector(
        b"AVCaptureDevice", b"requestAccessForMediaType:completionHandler:",
        {"arguments": {3: {"callable": {"retval": {"type": b"v"},
                                        "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}}}}}})
    return objc.lookUpClass("AVCaptureDevice")


def _mic_status() -> int:  # pragma: no cover - asks macOS
    return int(_capture_device().authorizationStatusForMediaType_("soun"))  # AVMediaTypeAudio


def mic_access(wait_s: float = 60.0) -> bool | None:  # pragma: no cover - asks macOS
    """May SKIPPER hear you? The first time, macOS asks you, and this waits for your answer: without waiting, he'd
    listen to silence behind the question and say he heard nothing. None: you haven't answered."""
    import threading

    from ..screen import macos

    if not macos.IS_MAC:
        return True
    try:
        status = _mic_status()
        if status != _MIC_UNASKED:
            return status == _MIC_ALLOWED
        answered = threading.Event()
        _capture_device().requestAccessForMediaType_completionHandler_("soun", lambda granted: answered.set())
        answered.wait(wait_s)
        status = _mic_status()
        return None if status == _MIC_UNASKED else status == _MIC_ALLOWED
    except Exception:  # macOS doesn't say: try the microphone anyway
        return True


def is_on(key: str) -> bool:  # pragma: no cover - asks macOS
    from ..screen import macos

    if not macos.IS_MAC:
        return True
    try:
        if key == "screen":
            return macos.can_record_screen()
        if key == "accessibility":
            return macos.can_control()
        if key == "input":
            return macos.can_listen_keys()
        if key == "microphone":
            return _mic_status() == _MIC_ALLOWED
    except (OSError, AttributeError, ValueError):
        return False
    return False


def ask(key: str) -> bool:  # pragma: no cover - shows macOS prompts
    """Ask macOS to list SKIPPER on that page (the first time, with its own prompt). True when macOS shows
    a prompt you can answer right there, so there's no page to open."""
    from ..screen import macos

    try:
        if key == "screen":
            macos.ask_screen_recording()
        elif key == "input":
            macos.ask_input_monitoring()
        elif key == "accessibility":
            import objc
            from Foundation import NSDictionary

            ax = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
            ax.AXIsProcessTrustedWithOptions.restype = ctypes.c_bool
            ax.AXIsProcessTrustedWithOptions.argtypes = [ctypes.c_void_p]
            options = NSDictionary.dictionaryWithObject_forKey_(True, "AXTrustedCheckOptionPrompt")
            ax.AXIsProcessTrustedWithOptions(ctypes.c_void_p(objc.pyobjc_id(options)))
        elif key == "microphone" and _mic_status() == _MIC_UNASKED:
            _capture_device().requestAccessForMediaType_completionHandler_("soun", lambda granted: None)
            return True
    except (OSError, AttributeError, ValueError):
        pass
    return False


def open_url(url: str) -> None:  # pragma: no cover - opens System Settings
    subprocess.run(["open", url], check=False)


# The names `tccutil reset` uses. On macOS 27.3 the clicking switch has moved, and its name isn't known yet.
SERVICES = {"screen": "ScreenCapture", "accessibility": "Accessibility", "input": "ListenEvent",
            "microphone": "Microphone"}


def can_reset(key: str, version: tuple[int, int]) -> bool:
    return key in SERVICES and not (key == "accessibility" and version >= (27, 3))


def reset_command(key: str, bundle_id: str, version: tuple[int, int] = (0, 0)) -> list[str] | None:
    """Forget SKIPPER's entry for this one permission (never every app's), so the app as it is now can be
    added fresh. A rebuilt SKIPPER.app counts as a new app to macOS: its old switch can stay on and still
    not work. None: it can't be reset here."""
    return ["tccutil", "reset", SERVICES[key], bundle_id] if can_reset(key, version) else None


def reset_accessibility_command(bundle_id: str) -> list[str]:
    return ["tccutil", "reset", "Accessibility", bundle_id]


def reset(key: str, bundle_id: str, version: tuple[int, int]) -> bool:  # pragma: no cover - changes macOS settings
    cmd = reset_command(key, bundle_id, version)
    return bool(cmd) and subprocess.run(cmd, check=False, capture_output=True).returncode == 0


def beside(settings: tuple[float, float, float, float], screen: tuple[float, float, float, float],
           size: tuple[float, float], gap: float = 12) -> tuple[float, float]:
    """Where the Permissions window goes so System Settings stays in view: the top-left corner, in screen
    coordinates from the top left (as window positions are). To its right if there's room, else to its
    left, else over the right edge of the screen; its top level with System Settings' top."""
    sx, sy, sw, _ = settings
    x0, y0, w0, h0 = screen
    w, h = size
    if sx + sw + gap + w <= x0 + w0:
        x = sx + sw + gap
    elif sx - gap - w >= x0:
        x = sx - gap - w
    else:
        x = x0 + w0 - w - gap
    return x, max(y0, min(sy, y0 + h0 - h))


def relaunch_command(app: str, launcher_pid: int) -> list[str]:
    """Open SKIPPER.app again once this copy has quit. SKIPPER.app's launcher exits only after SKIPPER
    does, and opening the app while it is still there would just bring the old one to the front."""
    return ["/bin/sh", "-c", f"while kill -0 {int(launcher_pid)} 2>/dev/null; do sleep 0.2; done; "
                             f"/usr/bin/open {shlex.quote(app)}"]


# ---- the guided setup ---------------------------------------------------------------------------


class Setup:
    """Walks you through what's missing, one System Settings page at a time.

    `start()` opens the first page; `tick()` (once a second while the window is open) notices when
    that switch is on and opens the next page by itself. Screen Recording (and Input Monitoring, if you
    turn it on) only count once SKIPPER has restarted, so after those `next()` moves on and the window
    offers a restart."""

    def __init__(self, control: str, who: str = "SKIPPER", check: Callable[[str], bool] = is_on,
                 asker: Callable[[str], bool] = ask, opener: Callable[[str], None] = open_url,
                 version: tuple[int, int] | None = None) -> None:
        self.control, self.who = control, who
        self._check, self._ask, self._open = check, asker, opener
        self.version = macos_version() if version is None else version
        self.permissions = permissions_for(self.version)
        self.by_key = {p.key: p for p in self.permissions}
        self.on = {p.key: bool(check(p.key)) for p in self.permissions}
        self.current: Permission | None = None
        self.asked: list[str] = []  # in the order you were taken to them

    def needed(self) -> list[Permission]:
        return [p for p in self.permissions if p.needed(self.control)]

    @property
    def can_reset(self) -> bool:
        """Can SKIPPER's own clicking switch be reset? Not yet on 27.3, whose name for it isn't known."""
        return can_reset("accessibility", self.version)

    def state(self, p: Permission) -> str:
        """on, needed, optional, restart (switched on, applies once SKIPPER restarts) or not needed."""
        if self.on[p.key]:
            return "on"
        if not p.needed(self.control):
            return "not needed"
        if p.restart and p.key in self.asked and p is not self.current:
            return "restart"
        return "optional" if p.optional else "needed"

    def missing(self) -> list[Permission]:
        """Required ones that are off, in the order to set them up."""
        return [p for p in self.needed() if not p.optional and not self.on[p.key]]

    def all_set(self) -> bool:
        return not self.missing()

    def restart_needed(self) -> bool:
        return any(self.state(p) == "restart" for p in self.permissions)

    def instruction(self) -> str:
        """What to do right now, in one sentence."""
        if self.current is not None:
            return f"In System Settings > {self.current.name}: " + self.current.how.format(who=self.who)
        if self.restart_needed():
            return f"Restart {self.who} to finish: macOS applies Screen Recording only then."
        if self.all_set():
            return f"All set. {self.who} has what he needs to see and use your Mac."
        return f"Click Set up and {self.who} opens each page in System Settings and tells you what to do."

    def start(self, p: Permission | None = None) -> Permission | None:
        """Take you to `p` (or the first one still to do): list SKIPPER there and open its page."""
        p = p or self._next_to_do()
        self.current = p
        if p is None:
            return None
        if p.key not in self.asked:
            self.asked.append(p.key)
        if not self._ask(p.key):  # a prompt of macOS's own needs no page
            self._open(p.url)
        return p

    def next(self) -> Permission | None:
        """Leave this one (its switch is on, or applies after a restart) and go to the next."""
        done, self.current = self.current, None
        return self.start(self._next_to_do(after=done))

    def tick(self) -> bool:
        """Look again. True if anything changed, so the window redraws; when the page you're on is
        done, the next one opens."""
        before = dict(self.on)
        self.on = {p.key: bool(self._check(p.key)) for p in self.permissions}
        if self.current is not None and self.on[self.current.key]:
            self.next()
            return True
        return self.on != before

    def _next_to_do(self, after: Permission | None = None) -> Permission | None:
        todo = [p for p in self.missing() if not (p.restart and p.key in self.asked)]
        if after is not None:
            todo = [p for p in todo if p is not after]
        return todo[0] if todo else None


# ---- what the panel says at start ----------------------------------------------------------------


def missing(control: str) -> list[str]:  # pragma: no cover - asks macOS
    from ..screen import macos

    if not macos.IS_MAC:
        return []
    return [p.name for p in permissions_for() if p.needed(control) and not p.optional and not is_on(p.key)]


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def note(control: str, who: str | None = None, need: list[str] | None = None) -> str | None:
    """The line the panel shows at start when something is missing."""
    need = missing(control) if need is None else need
    if not need:
        return None
    who = who or owner()
    return (f"To use your Mac, {who} needs {_join(need)} permission. Permissions…, in his menu bar icon's menu, walks you through "
            f"it, one System Settings page at a time.")
