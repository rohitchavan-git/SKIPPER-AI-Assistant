"""The pill under the notch (Q13): one line on what he's doing while the panel is hidden, with Stop, Continue or
Show me. It's the notification too: when a task ends or he needs you, it shows in whatever app you're in. It never
has a button that pays or approves: those are answered in the panel. The decisions are in app/status.py."""

from __future__ import annotations

from typing import Callable

import objc
from AppKit import (
    NSBackingStoreBuffered,
    NSColor,
    NSMakeRect,
    NSPanel,
    NSScreen,
    NSView,
)
from Foundation import NSObject

from . import status
from .ui import _JOIN_SPACE, _PANEL_LEVEL, _SHARING_NONE, _STYLE_BORDERLESS, _STYLE_NONACTIVATING, FirstClickButton, label

H = 34
DONE_S = 6.0  # "Done" stays this long, then the pill goes


class _Capsule(NSView):  # pragma: no cover - draws
    def drawRect_(self, rect):
        from AppKit import NSBezierPath

        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(self.bounds(), H / 2, H / 2)
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.11, 0.12, 0.16, 0.94).setFill()
        path.fill()
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.59, 0.75, 1.0, 0.55).setStroke()
        path.setLineWidth_(1.0)
        path.stroke()


class Pill(NSObject):  # pragma: no cover - draws on screen; the logic is app/status.py
    def initWithActions_(self, actions: dict[str, Callable[[], None]]):
        self = objc.super(Pill, self).init()
        if self is None:
            return None
        self.actions = actions  # "Stop", "Continue", "Show me" -> what each does
        self.panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 360, H), _STYLE_BORDERLESS | _STYLE_NONACTIVATING, NSBackingStoreBuffered, False)
        self.panel.setLevel_(_PANEL_LEVEL)
        self.panel.setCollectionBehavior_(_JOIN_SPACE)
        self.panel.setOpaque_(False)
        self.panel.setBackgroundColor_(NSColor.clearColor())
        self.panel.setHasShadow_(True)
        self.panel.setHidesOnDeactivate_(False)
        self.panel.setSharingType_(_SHARING_NONE)  # never in his screenshots, nor in a recording
        self.text = ""
        self._done_timer = None
        return self

    @objc.python_method
    def show(self, line: str, buttons: tuple[str, ...], once: dict | None = None) -> None:
        """`once`: actions for these buttons only, this time (a routine's Run and Not now, a next step's Do it).
        A card with them stays until it's answered or taken away: "Done" fading doesn't take it."""
        self.once = once or {}
        if self.once and self._done_timer is not None:
            self._done_timer.invalidate()
            self._done_timer = None
        if not line:
            self.hide()
            return
        self.text = line
        text = label(line, 12, (235, 240, 255, 1.0))
        text.sizeToFit()
        tw = min(520, text.frame().size.width)  # a next step's whole request fits (suggest.MAX_LEN)
        bw = [max(64, 12 + 7 * len(b)) for b in buttons]
        width = 18 + tw + 10 + sum(bw) + 6 * len(buttons) + 10
        view = _Capsule.alloc().initWithFrame_(NSMakeRect(0, 0, width, H))
        text.setFrame_(NSMakeRect(18, (H - 16) / 2, tw, 16))
        view.addSubview_(text)
        x = 18 + tw + 10
        for b, w in zip(buttons, bw):
            button = FirstClickButton.buttonWithTitle_target_action_(b, self, "press:")
            button.setFrame_(NSMakeRect(x, 4, w, H - 8))
            button.setBezelStyle_(1)
            view.addSubview_(button)
            x += w + 6
        self.panel.setContentView_(view)
        screen = NSScreen.mainScreen().frame()
        top = NSScreen.mainScreen().visibleFrame()
        y = top.origin.y + top.size.height - H - 6  # just under the menu bar and the notch
        self.panel.setFrame_display_(NSMakeRect(screen.origin.x + (screen.size.width - width) / 2, y, width, H), True)
        self.panel.orderFrontRegardless()

    @objc.python_method
    def done(self, line: str) -> None:
        """"Done" for a few seconds, then gone."""
        self.show(line, ("Show me",))
        from Foundation import NSTimer

        if self._done_timer is not None:
            self._done_timer.invalidate()
        self._done_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            DONE_S, self, "fade:", None, False)

    def fade_(self, timer):
        self._done_timer = None
        self.hide()

    @objc.python_method
    def hide(self) -> None:
        self.text = ""
        self.panel.orderOut_(None)

    def press_(self, sender):
        title = str(sender.title())
        once = getattr(self, "once", {}) or {}
        act = once.get(title) or self.actions.get(title)
        if act is not None:
            act()
        if title in {"Show me", "Stop"} or title in once:
            self.once = {}
            self.hide()


def update(pill, menu_button, state: str, before: str, panel_shown: bool, task: str, done: bool,
           sounds_on: bool) -> bool:  # pragma: no cover - draws; each decision is tested in status.py
    """One change of state: the menu bar mark, the pill, the sound. Returns whether a task is now done and unseen."""
    from .sounds import play

    play(status.sound(before, state), sounds_on)
    sharing = status.sharing(status.window_names()) if not panel_shown else False
    why = status.notify(before, state, panel_shown, sharing)
    done = (done or why == "done") and not panel_shown
    if menu_button is not None:
        menu_button.setTitle_(status.MARKS[status.mark(state, done)])
    if panel_shown or sharing:
        pill.hide()
    elif why == "done":
        pill.done("Done \u00b7 open the panel for his answer")
    else:
        pill.show(status.pill(state, task), status.pill_buttons(state))
    return done
