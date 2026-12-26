"""Brains… and the welcome steps (menu bar icon), drawn here; the logic is brains.py and firstrun.py (Q8, Q9).

Brains: ChatGPT and Claude, each with whether it's installed and signed in, and one button for the next step:
Install (the vendor's command, in Terminal), Sign in (ChatGPT: the address and code Codex prints, shown here;
Claude: `claude auth login` in Terminal), or Use this brain.

Welcome: one step at a time, "Step 2 of 6", with its button, Not now (this step) and Skip setup.
"""

from __future__ import annotations

import threading
from typing import Callable

import objc
from AppKit import (
    NSApplication,
    NSBackingStoreBuffered,
    NSButton,
    NSColor,
    NSFontWeightSemibold,
    NSMakeRect,
    NSPasteboard,
    NSURL,
    NSWindow,
    NSWorkspace,
)
from Foundation import NSObject

from . import brains
from .firstrun import FirstRun
from .ui import _FLOATING_LEVEL, _STYLE_CLOSABLE, _STYLE_TITLED, FlippedView, label, on_main, text_height

WIDTH = 560


def _window(title: str, height: float) -> NSWindow:  # pragma: no cover - draws on screen
    w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(0, 0, WIDTH, height), _STYLE_TITLED | _STYLE_CLOSABLE, NSBackingStoreBuffered, False)
    w.setTitle_(title)
    w.setReleasedWhenClosed_(False)
    w.setLevel_(_FLOATING_LEVEL)
    return w


def _text(view, text: str, y: float, size: float = 13, bold: bool = False, grey: bool = False, x: float = 20,
          width: float = WIDTH - 40) -> float:  # pragma: no cover - draws on screen
    field = label(text, size, (255, 255, 255, 1.0), NSFontWeightSemibold) if bold else label(text, size)
    field.setTextColor_(NSColor.secondaryLabelColor() if grey else NSColor.labelColor())
    h = max(18, text_height(field, width))
    field.setFrame_(NSMakeRect(x, y, width, h))
    view.addSubview_(field)
    return y + h


class BrainsWindow(NSObject):  # pragma: no cover - draws on screen; the logic is brains.py
    def initWithUse_(self, use: Callable[[str], None]):
        self = objc.super(BrainsWindow, self).init()
        if self is None:
            return None
        self.use = use  # Settings > Brain: switch to this one
        self.window = _window("Brains", 300)
        self.found: list[brains.Brain] = []
        self.code = ("", "")
        self.message = "Checking…"
        self.signin = None
        self.buttons: list[tuple[str, str]] = []
        self.on_ready = None  # () -> None: a brain is signed in (the welcome's brain step)
        return self

    @objc.python_method
    def show(self) -> None:
        self.refresh()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.center()
        self.window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def refresh(self) -> None:
        self.message = "Checking…"
        self._draw()

        def run() -> None:
            found = brains.check()
            on_main(lambda: self._found(found))

        threading.Thread(target=run, name="skipper-brains", daemon=True).start()

    @objc.python_method
    def _found(self, found) -> None:
        self.found, self.message = found, ""
        if self.on_ready is not None and any(b.path and b.signed_in for b in found):
            self.on_ready()
        self._draw()

    @objc.python_method
    def _draw(self) -> None:
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 100))
        self.buttons = []
        y = _text(view, "SKIPPER thinks with ChatGPT or Claude, on the plan you already have. He never reads your "
                  "sign-in: each tool keeps its own.", 16, grey=True) + 14
        if self.message:
            y = _text(view, self.message, y) + 12
        for b in self.found:
            _text(view, b.name, y + 4, bold=True, width=220)
            _text(view, b.status, y + 26, size=12, grey=True, width=300)
            step = b.next_step or "use"
            title = {"install": "Install…", "sign in": "Sign in…", "use": "Use this brain"}[step]
            button = NSButton.buttonWithTitle_target_action_(title, self, "act:")
            button.setFrame_(NSMakeRect(WIDTH - 170, y + 6, 150, 30))
            button.setTag_(len(self.buttons))
            view.addSubview_(button)
            self.buttons.append((b.key, step))
            y += 64
        url, code = self.code
        if url and code:
            y = _text(view, f"On the page that opened, sign in to ChatGPT and enter this code: {code}", y + 4) + 6
            again = NSButton.buttonWithTitle_target_action_("Open the page again", self, "openCode:")
            again.setFrame_(NSMakeRect(20, y, 180, 30))
            view.addSubview_(again)
            copy = NSButton.buttonWithTitle_target_action_("Copy the code", self, "copyCode:")
            copy.setFrame_(NSMakeRect(210, y, 150, 30))
            view.addSubview_(copy)
            y += 40
        again = NSButton.buttonWithTitle_target_action_("Check again", self, "recheck:")
        again.setFrame_(NSMakeRect(20, y + 4, 130, 30))
        view.addSubview_(again)
        y += 52
        view.setFrame_(NSMakeRect(0, 0, WIDTH, y))
        self.window.setContentView_(view)
        self.window.setContentSize_((WIDTH, y))

    def act_(self, sender):
        key, step = self.buttons[int(sender.tag())]
        brain = next(b for b in self.found if b.key == key)
        if step == "install":
            brains.in_terminal(brains.INSTALL[key])
            self.message = f"Installing {brain.name} in Terminal. Click Check again when it's done."
        elif step == "sign in" and key == "chatgpt":
            self.message = "Starting the ChatGPT sign-in…"
            self.signin = brains.CodexSignIn(brain.path, lambda u, c: on_main(lambda: self._code(u, c)),
                                             lambda ok: on_main(lambda: self._signed(ok)))
            self.signin.start()
        elif step == "sign in":
            brains.in_terminal(brains.claude_sign_in_command(brain.path))
            self.message = "Sign in to Claude in the Terminal window that opened. Click Check again when it's done."
        else:
            self.use(key)
            self.message = f"SKIPPER now thinks with {brain.name}."
        self._draw()

    @objc.python_method
    def _code(self, url: str, code: str) -> None:
        self.code, self.message = (url, code), ""
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(url))
        self._draw()

    @objc.python_method
    def _signed(self, ok: bool) -> None:
        self.code = ("", "")
        self.message = "Signed in to ChatGPT." if ok else "The ChatGPT sign-in didn't finish. Try Sign in again."
        self.refresh()

    def openCode_(self, sender):
        if self.code[0]:
            NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(self.code[0]))

    def copyCode_(self, sender):
        pb = NSPasteboard.generalPasteboard()
        pb.clearContents()
        pb.setString_forType_(self.code[1], "public.utf8-plain-text")

    def recheck_(self, sender):
        self.refresh()


class WelcomeWindow(NSObject):  # pragma: no cover - draws on screen; the logic is firstrun.py
    def initWithHome_actions_(self, home, actions: dict[str, Callable[[], None]]):
        self = objc.super(WelcomeWindow, self).init()
        if self is None:
            return None
        self.first = FirstRun(home)
        self.actions = actions  # step key -> what its button does
        self.window = _window("Welcome to SKIPPER", 260)
        self.checks: dict[str, Callable[[], bool]] = {}  # step key -> is it done already? (Screen Recording on)
        return self

    @objc.python_method
    def show(self) -> None:
        self.first.start()
        self._draw()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.center()
        self.window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def mark(self, key: str) -> None:
        """A step happened (a brain signed in, a task finished, the shortcut pressed): on to the next."""
        if self.first.done(key) and self.window.isVisible():
            self._draw()

    @objc.python_method
    def _draw(self) -> None:
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 100))
        step = self.first.current()
        while step is not None and self.checks.get(step.key, lambda: False)():
            self.first.done(step.key)  # already done before you got here (Screen Recording was on)
            step = self.first.current()
        if step is None:
            took = self.first.seconds_to_first_task()
            y = _text(view, "You're set up", 20, size=17, bold=True) + 10
            y = _text(view, "Open me with the shortcut or the menu bar icon whenever you need me."
                      + (f" Your first task took {took:.0f} seconds from the welcome." if took else ""), y) + 20
            done = NSButton.buttonWithTitle_target_action_("Done", self, "close:")
            done.setFrame_(NSMakeRect(WIDTH - 120, y, 100, 30))
            view.addSubview_(done)
            y += 50
        else:
            n, total = self.first.position()
            y = _text(view, f"Step {n} of {total}", 18, size=11, grey=True) + 4
            y = _text(view, step.title, y, size=17, bold=True) + 8
            y = _text(view, step.text, y) + 20
            main = NSButton.buttonWithTitle_target_action_(step.button, self, "doStep:")
            main.setFrame_(NSMakeRect(20, y, 200, 32))
            main.setKeyEquivalent_("\r")
            view.addSubview_(main)
            later = NSButton.buttonWithTitle_target_action_("Not now", self, "passStep:")
            later.setFrame_(NSMakeRect(230, y, 110, 32))
            view.addSubview_(later)
            skip = NSButton.buttonWithTitle_target_action_("Skip setup", self, "skipAll:")
            skip.setFrame_(NSMakeRect(WIDTH - 140, y, 120, 32))
            view.addSubview_(skip)
            y += 52
        view.setFrame_(NSMakeRect(0, 0, WIDTH, y))
        self.window.setContentView_(view)
        self.window.setContentSize_((WIDTH, y))

    def doStep_(self, sender):
        step = self.first.current()
        if step is None:
            return
        act = self.actions.get(step.key)
        if act is not None:
            act()
        if step.key == "welcome":
            self.first.done("welcome")
        self._draw()

    def passStep_(self, sender):
        step = self.first.current()
        if step is not None:
            self.first.pass_step(step.key)
        self._draw()

    def skipAll_(self, sender):
        self.first.skip()
        self.window.orderOut_(None)

    def close_(self, sender):
        self.window.orderOut_(None)


class MemoryWindow(NSObject):  # pragma: no cover - draws on screen; the logic is memory.py
    """Memory… (#12): each fact he remembers, where it came from and when, with Delete; and Forget everything."""

    def initWithMemory_(self, memory):
        self = objc.super(MemoryWindow, self).init()
        if self is None:
            return None
        self.memory = memory
        self.window = _window("What He Remembers", 300)
        self.shown: list[str] = []
        return self

    @objc.python_method
    def show(self) -> None:
        self._draw()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.center()
        self.window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def _draw(self) -> None:
        import time

        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 100))
        entries = list(reversed(self.memory.entries()))  # newest first
        self.shown = [e.text for e in entries]
        y = _text(view, "What he remembers goes to the brain with each request, so it can use it. Delete anything "
                  "you'd rather he didn't know. Private mode (Settings) stops him remembering anything new.", 16,
                  grey=True) + 14
        if not entries:
            y = _text(view, "He doesn't remember anything about you yet. Say \u201cremember that…\u201d to teach him.",
                      y) + 14
        for i, e in enumerate(entries):
            _text(view, e.text, y, width=WIDTH - 170)
            when = time.strftime("%d %b %Y", time.localtime(e.when)) if e.when else ""
            about = " \u00b7 ".join(x for x in (e.project and f"for {e.project}", e.source, when) if x)
            h = 22
            if about:
                _text(view, about, y + 20, size=11, grey=True, width=WIDTH - 170)
                h = 40
            delete = NSButton.buttonWithTitle_target_action_("Delete", self, "deleteFact:")
            delete.setFrame_(NSMakeRect(WIDTH - 120, y - 2, 100, 28))
            delete.setTag_(i)
            delete.setAccessibilityLabel_(f"Delete: {e.text}")
            view.addSubview_(delete)
            y += h + 12
        if entries:
            everything = NSButton.buttonWithTitle_target_action_("Forget Everything…", self, "forgetAll:")
            everything.setFrame_(NSMakeRect(20, y + 4, 170, 30))
            view.addSubview_(everything)
            y += 44
        y += 12
        view.setFrame_(NSMakeRect(0, 0, WIDTH, y))
        self.window.setContentView_(view)
        self.window.setContentSize_((WIDTH, min(y, 620)))

    def deleteFact_(self, sender):
        i = int(sender.tag())
        if 0 <= i < len(self.shown):
            self.memory.delete(self.shown[i])
        self._draw()

    def forgetAll_(self, sender):
        from AppKit import NSAlert

        alert = NSAlert.alloc().init()
        alert.setMessageText_("Forget everything he remembers?")
        alert.setInformativeText_(f"A copy is kept in {self.memory.path}.bak, on this Mac.")
        alert.addButtonWithTitle_("Forget Everything")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() == 1000:
            self.memory.reset()
        self._draw()
