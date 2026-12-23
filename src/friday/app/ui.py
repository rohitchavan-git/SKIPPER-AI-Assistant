"""The panel on screen (macOS, PyObjC): a floating bar near the bottom of the screen, a menu
bar icon, and a settings window. The logic is in controller.py; this file only draws.

    ┌──────────────────────────────────────────────────────────────┐
    │ ● FRIDAY   Thinking…                                         │
    │ You: open Notes and start a note called Groceries            │
    │ Boss, opening Notes and starting your Groceries note.        │
    │ ⚙ open_app Notes                                             │
    │ ┌──────────────────────────────────────────────┐  🎤   ■     │
    │ │ Type a request or select the microphone to talk          │
    └──────────────────────────────────────────────────────────────┘

It never takes the keyboard while she uses your apps, it is left out of screenshots (so the
model never sees it), and it doesn't activate FRIDAY when it opens, so the app you were in
stays the one in front. Its colours and type come from the theme (theme.py): parchment by
default, with your monogram on a seal and your motto in the corner while she's idle.
"""

from __future__ import annotations

import os
import threading
from collections import deque
from typing import Callable

import objc
from AppKit import (
    NSAlert,
    NSAppearance,
    NSApplication,
    NSAttributedString,
    NSBackingStoreBuffered,
    NSBezierPath,
    NSButton,
    NSColor,
    NSEvent,
    NSFont,
    NSFontAttributeName,
    NSFontWeightRegular,
    NSFontWeightSemibold,
    NSForegroundColorAttributeName,
    NSImage,
    NSKernAttributeName,
    NSMakePoint,
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSPanel,
    NSPopUpButton,
    NSScreen,
    NSScrollView,
    NSStatusBar,
    NSTextAlignmentLeft,
    NSTextAlignmentRight,
    NSTextField,
    NSTextView,
    NSView,
    NSWindow,
)
from Foundation import NSObject
from PyObjCTools import AppHelper

from .. import theme as looks
from .settings import SETTINGS, shortcut_label

W = 640  # panel width, points
PAD = 16
INPUT_H = 38
BG = (24, 24, 27, 0.97)
FIELD_BG = (44, 44, 48, 1.0)
DIM = (160, 160, 170, 1.0)
ACCENT = (255, 43, 179, 1.0)
STATE_TEXT = {
    "idle": "",
    "listening": "Listening… click the waveform when you're done",
    "thinking": "Thinking…",
    "acting": "Using your Mac · Esc twice or move the mouse to stop",
    "guiding": "Showing you how · click each numbered step",
    "asking": "Waiting for your answer",
}
VOICE_STATE_TEXT = {  # when her ears are on while she works
    "acting": "Using your Mac · say \u201cstop\u201d, press Esc twice or move the mouse",
    "guiding": "Showing you how · click each step, or say \u201cstop\u201d",
    "asking": "Say yes or no, or click",
}
_STYLE_BORDERLESS = 0
_STYLE_NONACTIVATING = 1 << 7
_STYLE_TITLED, _STYLE_CLOSABLE = 1 << 0, 1 << 1
_PANEL_LEVEL = 25  # NSStatusWindowLevel: above other apps' always-on-top windows, like Spotlight
_FLOATING_LEVEL = 3  # settings windows: above your normal windows
_JOIN_SPACE = (1 << 1) | (1 << 8)  # move to the active Space; show over full-screen apps
_SHARING_NONE = 0  # left out of screenshots and screen recordings
_ALLOW_KEY = [True]  # the panel takes the keyboard only while she isn't using your apps
_LOOK = [looks.current()]  # the theme the panel is drawn in (apply_look changes it)


def color(rgba) -> NSColor:
    r, g, b, a = rgba
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, a)


def on_main(fn: Callable[[], None], wait: bool = False) -> None:
    """Run on the main thread (all drawing must). With wait, return once it has run."""
    if threading.current_thread() is threading.main_thread():
        fn()
        return
    done = threading.Event()

    def run() -> None:
        try:
            fn()
        finally:
            done.set()

    AppHelper.callAfter(run)
    if wait:
        done.wait(2)


def label(text: str, size: float, rgba=(255, 255, 255, 1.0), weight=NSFontWeightRegular) -> NSTextField:
    f = NSTextField.wrappingLabelWithString_(text)
    f.setFont_(NSFont.systemFontOfSize_weight_(size, weight))
    f.setTextColor_(color(rgba))
    f.setSelectable_(True)
    return f


def rgb(c, alpha: float = 1.0) -> NSColor:
    return color(tuple(c) + (alpha,))


def _rounded(rect, r: float):
    return NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, r, r)


def _inset(rect, d: float):
    return NSMakeRect(rect.origin.x + d, rect.origin.y + d, rect.size.width - 2 * d, rect.size.height - 2 * d)


def _diamond(cx: float, cy: float, r: float):
    path = NSBezierPath.bezierPath()
    path.moveToPoint_(NSMakePoint(cx, cy - r))
    path.lineToPoint_(NSMakePoint(cx + r, cy))
    path.lineToPoint_(NSMakePoint(cx, cy + r))
    path.lineToPoint_(NSMakePoint(cx - r, cy))
    path.closePath()
    return path


def symbol_button(name: str, tip: str, target, action: str) -> NSButton:
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, tip)
    b = NSButton.buttonWithImage_target_action_(image, target, action)
    b.setBordered_(False)
    b.setContentTintColor_(NSColor.whiteColor())
    b.setToolTip_(tip)
    return b


def _pointer_screen():
    """The display with the pointer (NSScreen), or the main one."""
    loc = NSEvent.mouseLocation()
    for screen in NSScreen.screens():
        f = screen.frame()
        if f.origin.x <= loc.x < f.origin.x + f.size.width and f.origin.y <= loc.y < f.origin.y + f.size.height:
            return screen
    return NSScreen.screens()[0]


def _inside(point, frame) -> bool:
    x, y = point
    return frame.origin.x <= x < frame.origin.x + frame.size.width and \
        frame.origin.y <= y < frame.origin.y + frame.size.height

class FridayPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return _ALLOW_KEY[0]

    def canBecomeMainWindow(self):
        return False

    def cancelOperation_(self, sender):  # Esc when the text field isn't editing
        ui = getattr(self, "ui", None)
        if ui is not None:
            ui.escape()


class Background(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        t, b = _LOOK[0], self.bounds()
        path = _rounded(b, t.radius)
        rgb(t.paper, t.paper_alpha).setFill()
        path.fill()
        if not t.classic:
            rgb(t.frame, t.frame_alpha).setStroke()
            path.setLineWidth_(1)
            path.stroke()
            return
        # A double frame, like an old card: a brass line, a hairline inside it, studs at the corners
        outer = _rounded(_inset(b, 3.5), max(t.radius - 2, 1))
        rgb(t.frame).setStroke()
        outer.setLineWidth_(1.25)
        outer.stroke()
        inner = _rounded(_inset(b, 6.5), 1)
        rgb(t.frame, 0.55).setStroke()
        inner.setLineWidth_(0.5)
        inner.stroke()
        rgb(t.frame).setFill()
        w, h = b.size.width, b.size.height
        for cx, cy in ((6.5, 6.5), (w - 6.5, 6.5), (6.5, h - 6.5), (w - 6.5, h - 6.5)):
            _diamond(cx, cy, 3).fill()
        rule = getattr(self, "rule_y", 0)  # under the heading: a rule broken by a diamond
        if rule:
            pad, mid = PAD + 6, w / 2
            rgb(t.frame, 0.7).setStroke()
            for x0, x1 in ((pad, mid - 9), (mid + 9, w - pad)):
                line = NSBezierPath.bezierPath()
                line.moveToPoint_(NSMakePoint(x0, rule))
                line.lineToPoint_(NSMakePoint(x1, rule))
                line.setLineWidth_(0.75)
                line.stroke()
            rgb(t.frame).setFill()
            _diamond(mid, rule, 3.5).fill()

    def mouseDown_(self, event):  # dragging the empty part of the panel moves it
        self.window().performWindowDragWithEvent_(event)


class Box(NSView):
    """The rounded dark box the text field (or the waveform) sits in."""

    def drawRect_(self, rect):
        t = _LOOK[0]
        if not t.classic:
            rgb(t.field).setFill()
            _rounded(self.bounds(), 10).fill()
            return
        path = _rounded(_inset(self.bounds(), 0.5), 3)
        rgb(t.field).setFill()
        path.fill()
        rgb(t.frame, 0.7).setStroke()
        path.setLineWidth_(0.75)
        path.stroke()


class Dot(NSView):
    """Her dot; in the vintage looks, a wax seal with your monogram pressed into it."""

    def drawRect_(self, rect):
        t, b = _LOOK[0], self.bounds()
        rgb(t.seal).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(b).fill()
        if not t.classic:
            return
        ring = NSBezierPath.bezierPathWithOvalInRect_(_inset(b, 2.5))
        rgb(t.seal_ink, 0.5).setStroke()
        ring.setLineWidth_(0.75)
        ring.stroke()
        mono = getattr(self, "monogram", "")
        if mono:
            size = {1: 12.0, 2: 9.5}.get(len(mono), 7.5)
            attrs = {NSFontAttributeName: looks.nsfont(t, "title", size),
                     NSForegroundColorAttributeName: rgb(t.seal_ink)}
            text = NSAttributedString.alloc().initWithString_attributes_(mono, attrs)
            size = text.size()
            text.drawAtPoint_(NSMakePoint((b.size.width - size.width) / 2, (b.size.height - size.height) / 2 + 0.5))


class Waveform(NSView):
    """The microphone's level as moving bars. Clicking it says you're done talking."""

    def initWithFrame_(self, frame):
        self = objc.super(Waveform, self).initWithFrame_(frame)
        if self is None:
            return None
        self.levels = deque([0.0] * 48, maxlen=48)
        self.on_click = None
        return self

    @objc.python_method
    def push(self, value: float) -> None:
        self.levels.append(value)
        self.setNeedsDisplay_(True)

    def drawRect_(self, rect):
        b = self.bounds()
        n = len(self.levels)
        gap = (b.size.width - 24) / n
        mid = b.size.height / 2
        rgb(_LOOK[0].accent).setFill()
        for i, v in enumerate(self.levels):
            h = max(3.0, v * (b.size.height - 12))
            bar = NSMakeRect(12 + i * gap, mid - h / 2, max(2.0, gap * 0.55), h)
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bar, 1.5, 1.5).fill()

    def mouseDown_(self, event):
        if self.on_click:
            self.on_click()


class PanelUI(NSObject):
    """The view the controller talks to (see controller.View), and the windows."""

    def init(self):
        self = objc.super(PanelUI, self).init()
        if self is None:
            return None
        self.controller = None
        self.on_shortcut_change = None
        self.on_permissions = None  # ✨ > Permissions…
        self.voice = False  # her ears are on while she works (set by the controller)
        self._login = None  # (is it on?, turn it on or off) when running as FRIDAY.app
        self.shortcut = "ctrl+space"
        self._typing = False  # while she works, your keyboard is in her bar (you chose to type to her)
        self.state = "idle"
        self.request = ""
        self.reply: list[str] = []
        self.notes: deque[str] = deque(maxlen=2)
        self.bottom = None  # where the panel's bottom-left corner is, once placed or moved
        self.settings_window = None
        self.instructions_window = None
        self._build_panel()
        self._build_status_item()
        return self

    # ---- building ---------------------------------------------------------------

    @objc.python_method
    def _build_panel(self) -> None:
        style = _STYLE_BORDERLESS | _STYLE_NONACTIVATING
        p = FridayPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, W, 120), style, NSBackingStoreBuffered, False)
        p.ui = self
        p.setLevel_(_PANEL_LEVEL)
        p.setCollectionBehavior_(_JOIN_SPACE)
        p.setOpaque_(False)
        p.setBackgroundColor_(NSColor.clearColor())
        p.setHasShadow_(True)
        p.setHidesOnDeactivate_(False)  # FRIDAY is never the active app; the panel must stay up anyway
        p.setReleasedWhenClosed_(False)
        p.setBecomesKeyOnlyIfNeeded_(False)
        if os.environ.get("FRIDAY_PANEL_IN_SCREENSHOTS") != "1":  # for taking pictures of the panel itself
            p.setSharingType_(_SHARING_NONE)
        self.panel = p
        bg = Background.alloc().initWithFrame_(NSMakeRect(0, 0, W, 120))
        p.setContentView_(bg)
        self.bg = bg
        self.dot = Dot.alloc().initWithFrame_(NSMakeRect(PAD, PAD + 4, 8, 8))
        self.name_label = label("FRIDAY", 11, DIM, NSFontWeightSemibold)
        self.state_label = label("", 11, DIM)
        self.you_label = label("", 13, DIM)
        self.reply_label = label("", 16)
        self.notes_label = label("", 12, DIM)
        self.box = Box.alloc().initWithFrame_(NSMakeRect(0, 0, 100, INPUT_H))
        self.field = NSTextField.alloc().initWithFrame_(NSMakeRect(12, 9, 76, 21))
        f = self.field
        f.setBezeled_(False)
        f.setDrawsBackground_(False)
        f.setTextColor_(NSColor.whiteColor())
        f.setFont_(NSFont.systemFontOfSize_(15))
        f.setFocusRingType_(1)  # none
        f.cell().setSendsActionOnEndEditing_(False)
        f.cell().setUsesSingleLineMode_(True)
        f.cell().setScrollable_(True)
        f.setTarget_(self)
        f.setAction_("submit:")
        f.setDelegate_(self)
        self.box.addSubview_(f)
        self._placeholder("Type a request or select the microphone to talk")
        self.wave = Waveform.alloc().initWithFrame_(NSMakeRect(0, 0, 100, INPUT_H))
        self.wave.setToolTip_("Click when you're done talking")
        self.wave.on_click = lambda: self.controller and self.controller.stop_listening()
        self.mic_button = symbol_button("mic.fill", "Talk", self, "mic:")
        self.stop_button = symbol_button("stop.circle.fill", "Stop", self, "stop:")
        self.yes_button = NSButton.buttonWithTitle_target_action_("Yes", self, "yes:")
        self.no_button = NSButton.buttonWithTitle_target_action_("No", self, "no:")
        self.yes_button.setKeyEquivalent_("\r")
        for v in (self.dot, self.name_label, self.state_label, self.you_label, self.reply_label, self.notes_label,
                  self.box, self.wave, self.mic_button, self.stop_button, self.yes_button, self.no_button):
            bg.addSubview_(v)
        self.apply_look()

    @objc.python_method
    def apply_look(self, name: str | None = None) -> None:
        """Colours and type from the theme (theme.py): when the panel is built, and when you pick a look."""
        t = _LOOK[0] = looks.current(name)
        classic = t.classic
        # native controls (Yes, No, the text cursor) to match: light on parchment, dark otherwise
        light = sum(t.paper) > 3 * 128
        self.panel.setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameAqua" if light
                                                                else "NSAppearanceNameDarkAqua"))
        title = {NSFontAttributeName: looks.nsfont(t, "title", 13 if classic else 11, NSFontWeightSemibold),
                 NSForegroundColorAttributeName: rgb(t.ink if classic else t.faded)}
        if classic:
            title[NSKernAttributeName] = 3.0
        self.name_label.setAttributedStringValue_(NSAttributedString.alloc().initWithString_attributes_("FRIDAY",
                                                                                                     title))
        for f, kind, size, ink in ((self.state_label, "italic", 12.5 if classic else 11, t.faded),
                                   (self.you_label, "italic", 14 if classic else 13, t.faded),
                                   (self.reply_label, "body", 18 if classic else 16, t.ink),
                                   (self.notes_label, "type", 11.5 if classic else 12, t.faded)):
            f.setFont_(looks.nsfont(t, kind, size))
            f.setTextColor_(rgb(ink))
        self.state_label.setAlignment_(NSTextAlignmentRight if classic else NSTextAlignmentLeft)
        self.field.setFont_(looks.nsfont(t, "type", 15))
        self.field.setTextColor_(rgb(t.ink))
        self.mic_button.setContentTintColor_(rgb(t.ink))
        self.stop_button.setContentTintColor_(rgb(((t.seal if light else t.accent) if classic
                                                   else (255, 255, 255))))
        self.dot.monogram = looks.monogram() if classic else ""
        if self.state == "idle":
            self.state_label.setStringValue_(looks.motto())
        self._show_placeholder()
        for v in (self.bg, self.box, self.dot, self.wave):
            v.setNeedsDisplay_(True)
        self.layout()

    @objc.python_method
    def _placeholder(self, text: str) -> None:
        t = _LOOK[0]
        attrs = {NSForegroundColorAttributeName: rgb(t.faded), NSFontAttributeName: looks.nsfont(t, "italic", 15)}
        self.field.setPlaceholderAttributedString_(NSAttributedString.alloc().initWithString_attributes_(text, attrs))

    @objc.python_method
    def _build_status_item(self) -> None:
        item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
        image = NSImage.imageWithSystemSymbolName_accessibilityDescription_("sparkles", "FRIDAY")
        image.setTemplate_(True)
        item.button().setImage_(image)
        item.button().setToolTip_("FRIDAY")
        menu = NSMenu.alloc().init()
        self.open_item = menu.addItemWithTitle_action_keyEquivalent_("Open FRIDAY", "toggle:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Settings…", "openSettings:", ",")
        menu.addItemWithTitle_action_keyEquivalent_("Permissions…", "permissions:", "")
        self.login_item = menu.addItemWithTitle_action_keyEquivalent_("Start at Login", "toggleLogin:", "")
        self.login_item.setHidden_(True)
        menu.addItem_(NSMenuItem.separatorItem())
        menu.addItemWithTitle_action_keyEquivalent_("Quit FRIDAY", "quit:", "q")
        for it in menu.itemArray():
            it.setTarget_(self)
        item.setMenu_(menu)
        self.status_item = item

    # ---- layout -------------------------------------------------------------------

    @objc.python_method
    def _height_of(self, field: NSTextField, width: float) -> float:
        if not field.stringValue():
            return 0.0
        return float(field.cell().cellSizeForBounds_(NSMakeRect(0, 0, width, 10000)).height)

    @objc.python_method
    def layout(self) -> None:
        classic = _LOOK[0].classic
        pad = PAD + 6 if classic else PAD  # the vintage looks keep clear of the double frame
        inner = W - 2 * pad
        y = pad
        if classic:  # the seal, FRIDAY in engraved capitals, what she's doing on the right; then a rule
            self.dot.setFrame_(NSMakeRect(pad, y - 3, 24, 24))
            self.name_label.setFrame_(NSMakeRect(pad + 32, y + 1, 110, 20))
            self.state_label.setFrame_(NSMakeRect(pad + 150, y + 3, inner - 150, 18))
            y += 30
            self.bg.rule_y = y
            y += 12
        else:
            self.dot.setFrame_(NSMakeRect(pad, y + 4, 8, 8))
            self.name_label.setFrame_(NSMakeRect(pad + 14, y, 60, 16))
            self.state_label.setFrame_(NSMakeRect(pad + 76, y, inner - 76, 16))
            self.bg.rule_y = 0
            y += 24
        for f in (self.you_label, self.reply_label, self.notes_label):
            h = min(self._height_of(f, inner), 220 if f is self.reply_label else 40)
            f.setHidden_(h == 0)
            f.setFrame_(NSMakeRect(pad, y, inner, h))
            if h:
                y += h + 6
        y += 2
        asking, listening, idle = self.state == "asking", self.state == "listening", self.state == "idle"
        box_w = inner - 40  # one round button on the right: the microphone, or Stop while she's busy
        self.box.setFrame_(NSMakeRect(pad, y, box_w, INPUT_H))
        self.field.setFrame_(NSMakeRect(12, (INPUT_H - 21) / 2, box_w - 24, 21))
        self.wave.setFrame_(NSMakeRect(pad, y, box_w, INPUT_H))
        self.box.setHidden_(asking)  # when asking, the question is in her reply; Yes and No go here
        self.field.setHidden_(listening)
        self.wave.setHidden_(not listening)
        self.mic_button.setFrame_(NSMakeRect(pad + box_w + 8, y + 4, 30, 30))
        self.stop_button.setFrame_(NSMakeRect(pad + box_w + 8, y + 4, 30, 30))
        self.mic_button.setHidden_(not idle)
        self.stop_button.setHidden_(idle or asking)
        self.yes_button.setFrame_(NSMakeRect(pad, y + 4, 90, 30))
        self.no_button.setFrame_(NSMakeRect(pad + 98, y + 4, 90, 30))
        self.yes_button.setHidden_(not asking)
        self.no_button.setHidden_(not asking)
        height = y + INPUT_H + pad
        frame = self.panel.frame()
        if self.panel.isVisible() and frame.size.height:
            self.bottom = (frame.origin.x, frame.origin.y)  # keep where you dragged it
        else:  # coming up: on the display you're on (where you last put it, if that's on this display)
            here = _pointer_screen()
            if self.bottom is None or not _inside(self.bottom, here.frame()):
                vis = here.visibleFrame()
                self.bottom = (vis.origin.x + (vis.size.width - W) / 2, vis.origin.y + 72)
        self.panel.setFrame_display_(NSMakeRect(self.bottom[0], self.bottom[1], W, height), True)
        self.panel.contentView().setNeedsDisplay_(True)

    # ---- the controller's view (any thread) ----------------------------------------

    @objc.python_method
    def set_state(self, state: str) -> None:
        def run() -> None:
            self.state = state
            if state == "listening":
                self.heard_once = False
            if state in {"idle", "listening"}:
                self._typing = False
            texts = VOICE_STATE_TEXT if getattr(self, "voice", False) else {}
            self.state_label.setStringValue_(texts.get(state) or STATE_TEXT.get(state, "")
                                             or (looks.motto() if state == "idle" else ""))
            working = state in {"acting", "guiding"}
            _ALLOW_KEY[0] = not working or self._typing
            # While she acts, clicks go through the panel to what's under it (the model can't see the
            # panel, so it may click there). Moving the mouse to it stops her anyway.
            self.panel.setIgnoresMouseEvents_(state == "acting")
            if working:
                self._hand_over()
            self.field.setEditable_(state != "listening")  # busy: what you type joins her task, or comes next
            self._show_placeholder()
            if state == "idle" and self.panel.isKeyWindow():
                self.panel.makeFirstResponder_(self.field)
            self.layout()

        on_main(run)

    @objc.python_method
    def you(self, text: str) -> None:
        def run() -> None:
            self.reply = []
            self.notes.clear()
            self.you_label.setStringValue_(f"You: {text}")
            self.reply_label.setStringValue_("")
            self.notes_label.setStringValue_("")
            self.layout()

        on_main(run)

    @objc.python_method
    def hearing(self, text: str) -> None:
        """Your words so far, while you are still talking."""

        def run() -> None:
            if self.state != "listening":
                return  # a reading that came after you finished
            if not getattr(self, "heard_once", False):
                self.heard_once = True
                self.reply = []
                self.notes.clear()
                self.reply_label.setStringValue_("")
                self.notes_label.setStringValue_("")
            self.you_label.setStringValue_(f"You: {text} …")
            self.layout()

        on_main(run)

    @objc.python_method
    def her(self, sentence: str) -> None:
        def run() -> None:
            self.reply.append(sentence)
            text = " ".join(self.reply)
            self.reply_label.setStringValue_(text if len(text) < 700 else "… " + text[-700:])
            self.layout()

        on_main(run)

    @objc.python_method
    def note(self, text: str) -> None:
        def run() -> None:
            self.notes.append(text)
            self.notes_label.setStringValue_("\n".join(f"⚙ {n}" for n in self.notes))
            self.layout()

        on_main(run)

    @objc.python_method
    def level(self, value: float) -> None:
        on_main(lambda: self.wave.push(value))

    @objc.python_method
    def ask(self, question: str) -> None:
        def run() -> None:
            self.show()
            self.layout()

        on_main(run)

    @objc.python_method
    def release_focus(self) -> None:
        on_main(self._hand_over, wait=True)

    @objc.python_method
    def _keep_focus(self) -> bool:
        cfg = getattr(self.controller, "cfg", None)
        return (getattr(cfg, "keep_focus", "off") or "off").lower() == "on"

    @objc.python_method
    def _hand_over(self) -> None:
        """She is about to use your apps. Your keyboard goes back to your app, unless you are typing to
        her (Settings > Keep the keyboard in FRIDAY, or the shortcut while she works)."""
        typing_now = self.panel.isVisible() and self.field.currentEditor() is not None
        if self._typing or (self._keep_focus() and typing_now):
            self._take_keys()
        else:
            self._release()

    @objc.python_method
    def _take_keys(self) -> None:
        """Your keyboard to her bar, without taking the front from the app she works in: you type to her,
        and her keys go straight to that app (screen/hands.py)."""
        self._typing = True
        _ALLOW_KEY[0] = True
        self.panel.orderFrontRegardless()
        self.panel.makeKeyWindow()
        if self.field.currentEditor() is None:
            self.panel.makeFirstResponder_(self.field)
            editor = self.field.currentEditor()
            if editor is not None:
                editor.moveToEndOfDocument_(None)  # don't select what you had typed: you'd type over it
        self._show_placeholder()

    @objc.python_method
    def _give_back(self) -> None:
        self._typing = False
        if self.state in {"acting", "guiding"}:
            self._release()
        self._show_placeholder()

    # The bar as her hands see it (any thread): see screen/hands.py.
    @objc.python_method
    def in_bar(self) -> bool:
        return bool(self._typing)

    @objc.python_method
    def take_back(self) -> None:
        on_main(lambda: self._take_keys() if self._typing else None, wait=True)

    @objc.python_method
    def give_back(self) -> None:
        on_main(self._give_back, wait=True)

    @objc.python_method
    def _show_placeholder(self) -> None:
        key = shortcut_label(self.shortcut)
        if self.state in {"acting", "guiding"}:
            text = (f"Type to add to what she's doing, or \u201cstop\u201d \u00b7 {key} gives the keyboard back"
                    if self._typing else f"Working on it\u2026 {key} to type to her")
        elif self.state == "thinking":
            text = "Thinking\u2026 you can type what's next"
        else:
            text = "Type a request or select the microphone to talk"
        self._placeholder(text)

    @objc.python_method
    def _release(self) -> None:
        _ALLOW_KEY[0] = False
        app = NSApplication.sharedApplication()
        for w in (self.settings_window, self.instructions_window):
            if w is not None and w.isVisible():
                w.orderOut_(None)
        if app.isActive():
            app.deactivate()
        if self.panel.isKeyWindow():
            self.panel.orderOut_(None)  # the keyboard goes back to your app...
        self.panel.orderFrontRegardless()  # ...and the panel stays in view

    # ---- showing and hiding -----------------------------------------------------------

    @objc.python_method
    def show(self) -> None:
        self.layout()
        if self.state in {"acting", "guiding"}:  # in front, but the keyboard stays with your app
            self.panel.orderFrontRegardless()
            return
        self.panel.makeKeyAndOrderFront_(None)
        if self.state == "idle":
            self.panel.makeFirstResponder_(self.field)

    @objc.python_method
    def toggle_panel(self) -> None:
        if self.state in {"acting", "guiding"}:  # the keyboard to her bar and back, without stopping her
            if self._typing:
                self._give_back()
            else:
                self._take_keys()
            return
        if self.panel.isVisible() and (self.panel.isKeyWindow() or self.state == "idle"):
            if self.state == "idle":
                self.panel.orderOut_(None)
                return
        self.show()

    @objc.python_method
    def escape(self) -> None:
        c = self.controller
        if c is not None and c.busy:
            c.stop()
        elif self.field.stringValue():
            self.field.setStringValue_("")
        else:
            self.panel.orderOut_(None)

    # ---- actions (buttons, menu, text field) -----------------------------------------

    def submit_(self, sender):
        text = self.field.stringValue()
        if self.controller is not None and self.controller.submit(text):
            self.field.setStringValue_("")

    def mic_(self, sender):
        if self.controller is not None:
            self.controller.listen()

    def stop_(self, sender):
        if self.controller is not None:
            self.controller.stop()

    def yes_(self, sender):
        if self.controller is not None:
            self.controller.answer(True)

    def no_(self, sender):
        if self.controller is not None:
            self.controller.answer(False)

    def toggle_(self, sender):
        self.toggle_panel()

    def permissions_(self, sender):
        if self.on_permissions:
            self.on_permissions()

    @objc.python_method
    def enable_login_item(self, is_on, set_on) -> None:
        self._login = (is_on, set_on)
        self.login_item.setHidden_(False)
        self.login_item.setState_(1 if is_on() else 0)

    def toggleLogin_(self, sender):
        if self._login is None:
            return
        is_on, set_on = self._login
        try:
            set_on(not is_on())
        except OSError as e:
            self._alert("Couldn't change Start at Login", str(e))
        self.login_item.setState_(1 if is_on() else 0)

    def quit_(self, sender):
        if self.controller is not None:
            self.controller.stop()
        NSApplication.sharedApplication().terminate_(None)

    def control_textView_doCommandBySelector_(self, control, text_view, selector):
        name = selector.decode() if isinstance(selector, bytes) else str(selector)
        if name == "cancelOperation:":
            self.escape()
            return True
        return False

    # ---- settings ----------------------------------------------------------------------

    def openSettings_(self, sender):
        if self.settings_window is None:
            self.settings_window = self._build_settings()
        self._sync_settings()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.settings_window.center()
        self.settings_window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def _build_settings(self) -> NSWindow:
        height = 24 + sum(64 if s.note else 44 for s in SETTINGS) + 2 * 48 + 40
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 560, height), _STYLE_TITLED | _STYLE_CLOSABLE, NSBackingStoreBuffered, False)
        win.setTitle_("FRIDAY Settings")
        win.setReleasedWhenClosed_(False)
        win.setLevel_(_FLOATING_LEVEL)
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 560, height))
        win.setContentView_(view)
        self.popups = {}
        y = 24
        for s in SETTINGS:
            name = label(s.label, 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
            name.setTextColor_(NSColor.labelColor())
            name.setAlignment_(2)  # right
            name.setFrame_(NSMakeRect(20, y + 3, 150, 20))
            view.addSubview_(name)
            pop = NSPopUpButton.alloc().initWithFrame_pullsDown_(NSMakeRect(184, y, 340, 26), False)
            pop.addItemsWithTitles_([title for title, _ in s.choices])
            pop.setTarget_(self)
            pop.setAction_("settingChanged:")
            view.addSubview_(pop)
            self.popups[s.field] = (pop, s)
            if s.note:
                note = label(s.note, 11)
                note.setTextColor_(NSColor.secondaryLabelColor())
                note.setFrame_(NSMakeRect(186, y + 29, 340, 30))
                view.addSubview_(note)
            y += 64 if s.note else 44
        for title, action, text in (("Custom instructions", "editInstructions:", "Edit…"),
                                    ("Memory", "resetMemory:", "Reset FRIDAY's memory…")):
            name = label(title, 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
            name.setTextColor_(NSColor.labelColor())
            name.setAlignment_(2)
            name.setFrame_(NSMakeRect(20, y + 4, 150, 20))
            view.addSubview_(name)
            b = NSButton.buttonWithTitle_target_action_(text, self, action)
            b.setFrame_(NSMakeRect(180, y, 220, 30))
            view.addSubview_(b)
            y += 48
        where = label("Saved in ~/.friday/.env, so `friday` in a terminal uses them too.", 11)
        where.setTextColor_(NSColor.secondaryLabelColor())
        where.setFrame_(NSMakeRect(20, y, 520, 18))
        view.addSubview_(where)
        return win

    @objc.python_method
    def _sync_settings(self) -> None:
        cfg = self.controller.cfg
        for field, (pop, s) in self.popups.items():
            values = [v for _, v in s.choices]
            current = getattr(cfg, field, "")
            if field == "tts" and current not in values:
                current = "system" if current.startswith(("system", "openai", "elevenlabs")) else "screen"
            if field == "model" and current not in values:  # a model of your own choosing, like chatgpt:<model>
                current = "claude-code" if current.startswith(("claude-code", "claudecode", "cc")) else "chatgpt"
            if current in values:
                pop.selectItemAtIndex_(values.index(current))

    def settingChanged_(self, sender):
        for field, (pop, s) in self.popups.items():
            if pop is sender:
                value = s.choices[pop.indexOfSelectedItem()][1]
                if field == "shortcut" and self.on_shortcut_change is not None:
                    error = self.on_shortcut_change(value)
                    if error:
                        self._alert("That shortcut didn't work", error)
                        self._sync_settings()
                        return
                    self.shortcut = value
                    self.open_item.setTitle_(f"Open FRIDAY  ({shortcut_label(value)})")
                self.controller.update(field, value)
                if field == "theme":
                    self.apply_look(value)

    def editInstructions_(self, sender):
        if self.instructions_window is None:
            win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, 520, 360), _STYLE_TITLED | _STYLE_CLOSABLE, NSBackingStoreBuffered, False)
            win.setTitle_("Custom instructions")
            win.setReleasedWhenClosed_(False)
            win.setLevel_(_FLOATING_LEVEL)
            view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 520, 360))
            win.setContentView_(view)
            hint = label("How FRIDAY should behave, in your words. For example: \"Keep answers to one "
                         "sentence. Call me Rohit. Use Chrome, not Safari.\"", 12)
            hint.setTextColor_(NSColor.secondaryLabelColor())
            hint.setFrame_(NSMakeRect(20, 14, 480, 34))
            view.addSubview_(hint)
            scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 54, 480, 246))
            scroll.setHasVerticalScroller_(True)
            scroll.setBorderType_(2)
            text = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 0, 480, 246))
            text.setFont_(NSFont.systemFontOfSize_(13))
            text.setRichText_(False)
            scroll.setDocumentView_(text)
            view.addSubview_(scroll)
            save_b = NSButton.buttonWithTitle_target_action_("Save", self, "saveInstructions:")
            save_b.setKeyEquivalent_("\r")
            save_b.setFrame_(NSMakeRect(410, 312, 90, 30))
            cancel = NSButton.buttonWithTitle_target_action_("Cancel", self, "closeInstructions:")
            cancel.setFrame_(NSMakeRect(314, 312, 90, 30))
            view.addSubview_(save_b)
            view.addSubview_(cancel)
            self.instructions_text = text
            self.instructions_window = win
        self.instructions_text.setString_(self.controller.instructions())
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.instructions_window.center()
        self.instructions_window.makeKeyAndOrderFront_(None)

    def saveInstructions_(self, sender):
        self.controller.set_instructions(str(self.instructions_text.string()))
        self.instructions_window.orderOut_(None)

    def closeInstructions_(self, sender):
        self.instructions_window.orderOut_(None)

    def resetMemory_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Reset FRIDAY's memory?")
        alert.setInformativeText_("She forgets everything she remembered about you. A copy is kept in "
                                  "~/.friday/memory.json.bak.")
        alert.addButtonWithTitle_("Reset")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() == 1000:  # the first button
            n = self.controller.reset_memory()
            self._alert("Memory reset", f"She forgot {n} thing{'s' if n != 1 else ''}.")

    @objc.python_method
    def _alert(self, title: str, text: str) -> None:
        a = NSAlert.alloc().init()
        a.setMessageText_(title)
        a.setInformativeText_(text)
        a.runModal()


class FlippedView(NSView):
    def isFlipped(self):
        return True
