"""Permissions… (his menu bar icon's menu): one window that walks you through macOS's permissions, a page at a time.

Each permission shows whether it's on. Set up opens the first page in System Settings that still needs
you, with one sentence on what to do there, and moves this window beside System Settings; the moment its
switch is on, the next page opens by itself. At the top, the check-up (checkup.py) says what has changed
since SKIPPER last checked. The logic is permissions.Setup and checkup.Checkup; this file only draws it.
"""

from __future__ import annotations

from typing import Callable

import objc
from AppKit import (
    NSAlert,
    NSApplication,
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFontWeightSemibold,
    NSMakeRect,
    NSTimer,
    NSWindow,
)
from Foundation import NSObject

from . import permissions
from .permissions import FULL_DISK_URL, Setup, beside
from .ui import _FLOATING_LEVEL, _STYLE_CLOSABLE, _STYLE_TITLED, FlippedView, label, text_height

WIDTH = 600
_MARKS = {"on": "✓", "needed": "●", "restart": "↻", "optional": "○", "not needed": "○"}
_STATES = {"on": "On", "needed": "Needed", "restart": "Restart to finish", "optional": "Optional",
           "not needed": "Not needed now"}


def _colour(state: str):
    return {"on": NSColor.systemGreenColor(), "needed": NSColor.systemOrangeColor(),
            "restart": NSColor.systemBlueColor()}.get(state, NSColor.secondaryLabelColor())


def _confirm(title: str, text: str, yes: str) -> bool:  # pragma: no cover - waits for your click
    alert = NSAlert.alloc().init()
    alert.setMessageText_(title)
    alert.setInformativeText_(text)
    alert.addButtonWithTitle_(yes)
    alert.addButtonWithTitle_("Cancel")
    return alert.runModal() == 1000  # the first button


def _tell(title: str, text: str) -> None:  # pragma: no cover - waits for your click
    alert = NSAlert.alloc().init()
    alert.setMessageText_(title)
    alert.setInformativeText_(text)
    alert.runModal()


def settings_window() -> tuple[float, float, float, float] | None:  # pragma: no cover - asks macOS
    """Where System Settings' window is (x, y, w, h from the top left), or None if it isn't open."""
    from AppKit import NSRunningApplication

    from ..screen.displays import front_window

    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.systempreferences")
    return front_window(apps[0].processIdentifier()) if apps else None


class PermissionWindow(NSObject):
    """Build with `PermissionWindow.alloc().initWithSetup_(setup, ...)`; `show()` puts it on screen."""

    def initWithSetup_(self, setup: Setup):
        self = objc.super(PermissionWindow, self).init()
        if self is None:
            return None
        self.setup = setup
        self.bundle_id: str | None = None  # SKIPPER.app's, so its own entries can be reset
        self.on_restart: Callable[[], None] | None = None  # quit and open SKIPPER.app again
        self.checkup = None  # checkup.Checkup: what changed since SKIPPER last checked
        self.confirm = _confirm
        self.tell = _tell
        self.resetter = permissions.reset  # (key, bundle id, macOS version) -> done
        self.find_settings = settings_window
        self.reset_key: str | None = None  # the switch Reset… would reset
        self._docked_for: str | None = None  # the page this window was last moved beside
        self.timer = None
        self.window = self._build()
        self.refresh()
        return self

    # ---- building -----------------------------------------------------------------------------

    @objc.python_method
    def _text(self, view, text: str, x: float, y: float, w: float, size: float = 11, bold: bool = False,
              secondary: bool = True):
        f = label(text, size, (255, 255, 255, 1.0), NSFontWeightSemibold) if bold else label(text, size)
        f.setTextColor_(NSColor.secondaryLabelColor() if secondary else NSColor.labelColor())
        h = text_height(f, w)
        f.setFrame_(NSMakeRect(x, y, w, h))
        view.addSubview_(f)
        return f, h

    @objc.python_method
    def _button(self, view, title: str, action: str, x: float, y: float, w: float, tag: int = 0):
        b = NSButton.buttonWithTitle_target_action_(title, self, action)
        b.setFrame_(NSMakeRect(x, y, w, 30))
        b.setTag_(tag)
        view.addSubview_(b)
        return b

    @objc.python_method
    def _build(self) -> NSWindow:
        who = self.setup.who
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 100))
        y = 18.0
        _, h = self._text(view, f"Let {who} see and use your Mac", 20, y, WIDTH - 40, 16, bold=True,
                          secondary=False)
        y += h + 6
        _, h = self._text(view, "macOS lets only you turn these on, with your password or Touch ID. "
                                f"{who} opens each page in System Settings, says what to do there, and goes on "
                                "to the next one as soon as its switch is on.", 20, y, WIDTH - 40, 12)
        y += h + 10
        self.checkup_label, _ = self._text(view, "", 20, y, WIDTH - 40, 11, secondary=False)
        self.checkup_label.setFrame_(NSMakeRect(20, y, WIDTH - 40, 30))  # two lines, whatever it says
        y += 36

        self.rows = []
        for i, p in enumerate(self.setup.permissions):
            mark, _ = self._text(view, "●", 20, y + 1, 18, 14)
            name, _ = self._text(view, p.name, 44, y, 300, 13, bold=True, secondary=False)
            why, wh = self._text(view, p.why[0].upper() + p.why[1:] + ".", 44, y + 19, 300, 11)
            state, _ = self._text(view, "Needed", 350, y + 7, 116, 11)
            state.setAlignment_(2)  # right
            button = self._button(view, "Turn on…", "turnOn:", 474, y + 1, 106, tag=i)
            self.rows.append((p, mark, state, button))
            y += max(44, 19 + wh + 12)

        y += 4
        self.instruction, _ = self._text(view, "", 20, y, WIDTH - 40, 13, secondary=False)
        self.instruction.setFrame_(NSMakeRect(20, y, WIDTH - 40, 36))  # two lines, whatever it says
        self.instruction.setTextColor_(NSColor.controlAccentColor())
        y += 44
        self.setup_button = self._button(view, "Set up", "setUp:", 20, y, 150)
        self.setup_button.setKeyEquivalent_("\r")
        self.next_button = self._button(view, "Next step", "nextStep:", 20, y, 150)  # where Set up was
        self.restart_button = self._button(view, f"Restart {who}", "restart:", 178, y, 150)
        y += 48

        self.reset_note, h = self._text(view, self._reset_note("Accessibility"), 20, y, 370, 11)
        self.reset_note.setFrame_(NSMakeRect(20, y, 370, max(h, 44)))
        h = max(h, 44)
        self.reset_button = self._button(view, "Reset…", "resetSwitch:", 400, y + max(0, h - 30) / 2, 180)
        y += max(h, 30) + 14
        _, h = self._text(view, f"{who} doesn't need Full Disk Access. If you gave it, turning it off keeps your "
                                "private files out of his brain's reach.", 20, y, 370, 11)
        self._button(view, "Open Full Disk Access", "openFullDisk:", 400, y + max(0, h - 30) / 2, 180)
        y += max(h, 30) + 18
        _, h = self._text(view, f"{who} not in a list? Click + under it, press ⌘⇧G, paste and press Return.",
                          20, y, 370, 11)
        self._button(view, "Copy App Path", "copyAppPath:", 400, y + max(0, h - 30) / 2, 180)
        y += max(h, 30) + 14

        view.setFrame_(NSMakeRect(0, 0, WIDTH, y))
        self.height = y
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, WIDTH, y), _STYLE_TITLED | _STYLE_CLOSABLE, NSBackingStoreBuffered, False)
        win.setTitle_(f"{who} Permissions")
        win.setReleasedWhenClosed_(False)
        win.setLevel_(_FLOATING_LEVEL)
        win.setContentView_(view)
        win.setDelegate_(self)
        return win

    # ---- showing what's true now ---------------------------------------------------------------

    @objc.python_method
    def _reset_note(self, name: str) -> str:
        return (f"{name} is on in System Settings but still needed here? A rebuilt {self.setup.who}.app counts "
                "as a new app to macOS, so its old switch stays on without working.")

    @objc.python_method
    def refresh(self) -> None:
        s = self.setup
        found = self.checkup.run(s.on) if self.checkup is not None else []
        self.checkup_label.setHidden_(self.checkup is None)
        if self.checkup is not None:
            self.checkup_label.setStringValue_(self.checkup.summary(found))
            self.checkup_label.setTextColor_(NSColor.systemOrangeColor() if any(f.fix for f in found)
                                             else NSColor.secondaryLabelColor())
        for p, mark, state, button in self.rows:
            st = s.state(p)
            mark.setStringValue_(_MARKS[st])
            mark.setTextColor_(_colour(st))
            text = "Page open" if p is s.current else _STATES[st]
            state.setStringValue_(text)
            state.setTextColor_(_colour(st) if st in {"on", "restart"} else NSColor.secondaryLabelColor())
            button.setHidden_(st in {"on", "not needed"})
            button.setTitle_("Open again" if p is s.current else "Turn on…")
        self.instruction.setStringValue_(s.instruction())
        self.setup_button.setHidden_(s.all_set() or s.current is not None)
        self.setup_button.setTitle_("Continue" if s.asked else "Set up")
        self.next_button.setHidden_(s.current is None)
        self.restart_button.setHidden_(not (s.restart_needed() and self.on_restart is not None))
        self.reset_key = None
        if self.bundle_id is not None:
            stale = [f.key for f in found if f.fix == "reset"]
            if stale:
                self.reset_key = stale[0]
            elif s.can_reset and s.by_key["accessibility"].needed(s.control) and not s.on["accessibility"]:
                self.reset_key = "accessibility"
        self.reset_note.setHidden_(self.reset_key is None)
        self.reset_button.setHidden_(self.reset_key is None)
        if self.reset_key is not None:
            name = s.by_key[self.reset_key].name
            self.reset_note.setStringValue_(self._reset_note(name))
            self.reset_button.setTitle_(f"Reset {name}…" if len(name) <= 16 else "Reset…")

    @objc.python_method
    def dock(self) -> bool:
        """Move beside System Settings, once for each page it opens, so both stay in view. False until
        System Settings' window is there (it takes a moment to open)."""
        page = self.setup.current.key if self.setup.current is not None else None
        if page is None or page == self._docked_for:
            return False
        settings = self.find_settings()
        if settings is None:
            return False
        from AppKit import NSScreen

        screens = NSScreen.screens()
        if not screens:
            return False
        top = screens[0].frame().size.height  # window positions count from the top of the main screen
        cx, cy = settings[0] + settings[2] / 2, settings[1] + settings[3] / 2
        area = None
        for sc in screens:
            v = sc.visibleFrame()
            box = (v.origin.x, top - v.origin.y - v.size.height, v.size.width, v.size.height)
            if box[0] <= cx < box[0] + box[2] and box[1] <= cy < box[1] + box[3]:
                area = box
        if area is None:
            v = screens[0].visibleFrame()
            area = (v.origin.x, top - v.origin.y - v.size.height, v.size.width, v.size.height)
        size = self.window.frame().size
        x, y = beside(settings, area, (size.width, size.height))
        self.window.setFrameOrigin_((x, top - y - size.height))
        self._docked_for = page
        return True

    @objc.python_method
    def show(self) -> None:  # pragma: no cover - puts it on screen
        self.setup.tick()
        self.refresh()
        if self.timer is None:
            self.timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0, self, "tick:", None, True)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.center()
        self._docked_for = None  # beside System Settings again when it opens a page
        self.window.makeKeyAndOrderFront_(None)

    def tick_(self, timer):  # pragma: no cover - once a second while open
        if self.setup.tick():
            if self.checkup is not None:
                self.checkup.remember(self.setup.on)  # this switch now works for this SKIPPER.app
            self.refresh()
        self.dock()

    def windowWillClose_(self, notification):
        if self.timer is not None:
            self.timer.invalidate()
            self.timer = None
        self.setup.current = None

    # ---- buttons --------------------------------------------------------------------------------

    def setUp_(self, sender):
        self.setup.start()
        self.refresh()

    def turnOn_(self, sender):
        self.setup.start(self.setup.permissions[sender.tag()])
        self.refresh()

    def nextStep_(self, sender):
        self.setup.next()
        self.refresh()

    def restart_(self, sender):
        if self.on_restart is not None:
            self.on_restart()

    def resetSwitch_(self, sender):
        key = self.reset_key
        if key is None:
            return
        who, name = self.setup.who, self.setup.by_key[key].name
        if not self.confirm(f"Reset {who}'s {name} entry?",
                            f"macOS forgets {who}'s {name} switch and lists the {who}.app you have now. "
                            "Then turn it on again in System Settings, with your password or Touch ID.",
                            "Reset"):
            return
        if not self.resetter(key, self.bundle_id, self.setup.version):
            self.tell("macOS didn't let SKIPPER reset it",
                      f"In System Settings > {name}, select {who}, click − to remove it, then come back "
                      f"and click Turn on… next to {name}.")
        self.setup.on[key] = False
        self.setup.start(self.setup.by_key[key])
        self.refresh()

    def openFullDisk_(self, sender):
        self.setup._open(FULL_DISK_URL)

    def copyAppPath_(self, sender):  # for + in a System Settings list, then ⌘⇧G (Q4)
        from AppKit import NSPasteboard

        from .bundle import installed_app

        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(str(installed_app()), "public.utf8-plain-text")
