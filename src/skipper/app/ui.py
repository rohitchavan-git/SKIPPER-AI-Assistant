"""The panel on screen (macOS, PyObjC): a floating bar near the bottom of the screen, a menu
bar icon, and a settings window. The logic is in controller.py; this file only draws.

    ┌──────────────────────────────────────────────────────────────┐
    │ ◉ SKIPPER   Thinking…                                         │
    │ You: open Notes and start a note called Groceries            │
    │ Boss, opening Notes and starting your Groceries note.        │
    │ ✓ Opened Notes                                               │
    │ ┌──────────────────────────────────────────────┐  🎤   ■     │
    │ │ Ask anything                                             │
    └──────────────────────────────────────────────────────────────┘

While you talk it is the orb, your words under it, and Done and Cancel (app/orb.py has the orb's movements).

It never takes the keyboard while he uses your apps, it is left out of screenshots (so the
model never sees it), and it doesn't activate SKIPPER when it opens, so the app you were in
stays the one in front.
"""

from __future__ import annotations

import os
import threading
import time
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
    NSGradient,
    NSGraphicsContext,
    NSImage,
    NSImageSymbolConfiguration,
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSPanel,
    NSPopUpButton,
    NSScreen,
    NSScrollView,
    NSStatusBar,
    NSTextAlignmentCenter,
    NSTextAlignmentNatural,
    NSTextField,
    NSTextView,
    NSView,
    NSWindow,
    NSWorkspace,
)
from Foundation import NSObject, NSTimer
from PyObjCTools import AppHelper

from ..activity import Activity
from ..screen.safety import click_only, money_risk
from ..wake import DEFAULT_WAKE_WORD, clean_wake_word
from . import orb as orbs
from .status import PANEL_FONTS
from .settings import FULL_ACCESS_APPS_NOTE, SECTIONS, WAKE_WORD_NOTE, clean_app_list, shortcut_label, shown_choice, with_your_modes, \
    with_your_voices

W = 640  # panel width, points
PAD = 16
INPUT_H = 46  # the "Talk or type" capsule
RADIUS = 26
ORB = 34  # the orb in the bar
ORB_BIG = 104  # while you talk
# Siri's look on macOS 27: dark, nearly colourless glass; the only colour is in the orb
TINT = (14, 15, 19, 0.62)  # over the Mac's own glass, so white text reads on any window
SOLID = (28, 29, 33, 1.0)  # with Reduce Transparency, or where there's no glass to use
EDGE = (255, 255, 255, 0.20)
FIELD_BG = (255, 255, 255, 0.09)
FIELD_EDGE = (255, 255, 255, 0.14)
DIM = (235, 235, 245, 0.62)
PLACEHOLDER = (235, 235, 245, 0.62)
STATE_TEXT = {
    "idle": "",
    "listening": "Listening\u2026",
    "thinking": "Thinking…",
    "acting": "Controlling your computer · move the mouse to take over, Esc twice to stop",
    "guiding": "Showing you how · click each numbered step",
    "asking": "Waiting for your answer",
    "asking money": "Click Yes to pay, or No",  # a spoken or typed yes doesn't spend money
    "asking click": "Click Yes to go ahead, or No",  # nor does it do what can't be taken back (#1)
    "paused": "Your turn · Carry on (Return) or Stop",
}
VOICE_STATE_TEXT = {  # when his ears are on while he works
    "acting": "Controlling your computer · say \u201cstop\u201d, or move the mouse to take over",
    "guiding": "Showing you how · click each step, or say \u201cstop\u201d",
    "asking": "Say yes or no, or click",
    "asking money": "Click Yes to pay, or say no",
    "asking click": "Click Yes to go ahead, or say no",
    "paused": "Your turn · Carry on, or say \u201ccarry on\u201d",
}
_STYLE_BORDERLESS = 0
_STYLE_NONACTIVATING = 1 << 7
_STYLE_TITLED, _STYLE_CLOSABLE, _STYLE_RESIZABLE = 1 << 0, 1 << 1, 1 << 3
SETTINGS_W, SETTINGS_NOTE_W = 560, 340
ACTIVITY_W = 600  # the Activity window
ACTIVITY_SHOWN = 3  # a finished task with more steps than this shows them when you ask
SETTINGS_MARGIN = 24  # space kept clear above and below the settings window
_PANEL_LEVEL = 25  # NSStatusWindowLevel: above other apps' always-on-top windows, like Spotlight
_FLOATING_LEVEL = 3  # settings windows: above your normal windows
_JOIN_SPACE = (1 << 1) | (1 << 8)  # move to the active Space; show over full-screen apps
_PLUS_LIGHTER = 13  # NSCompositingOperationPlusLighter
_SHARING_NONE = 0  # left out of screenshots and screen recordings
_ALLOW_KEY = [True]  # the panel takes the keyboard only while he isn't using your apps


def reduce_transparency() -> bool:
    """System Settings > Accessibility > Display > Reduce transparency (Q16): the glass becomes solid."""
    try:
        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceTransparency())
    except Exception:
        return False


def reduce_motion() -> bool:
    """System Settings > Accessibility > Motion > Reduce motion: the orb changes, but doesn't keep moving."""
    try:
        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())
    except Exception:
        return False


def mac_voices_or_none() -> list[tuple[str, str]]:
    from ..speech.tts import mac_voices

    try:
        return mac_voices()
    except Exception:  # Settings opens without them
        return []


def make_glass(frame):
    """The Mac's own glass for the panel to sit on: Liquid Glass from macOS 26, the dark blur before it. None when
    neither can be made; the panel is then solid."""
    try:
        view = objc.lookUpClass("NSGlassEffectView").alloc().initWithFrame_(frame)
        view.setCornerRadius_(RADIUS)
        return view
    except Exception:  # macOS 25 and older don't have it
        pass
    try:
        from AppKit import NSVisualEffectView

        view = NSVisualEffectView.alloc().initWithFrame_(frame)
        view.setMaterial_(13)  # HUD window
        view.setBlendingMode_(0)  # what's behind the window
        view.setState_(1)  # active, though SKIPPER never is the active app
        view.setWantsLayer_(True)
        view.layer().setMasksToBounds_(True)
        view.layer().setCornerRadius_(RADIUS)
        return view
    except Exception:
        return None


def announce(text: str) -> None:
    """VoiceOver reads it out, when VoiceOver is on (Q16): his questions, and his answer when he's done."""
    text = " ".join((text or "").split())
    if not text:
        return
    try:
        if not NSWorkspace.sharedWorkspace().isVoiceOverEnabled():
            return
        from AppKit import (
            NSAccessibilityAnnouncementKey,
            NSAccessibilityAnnouncementRequestedNotification,
            NSAccessibilityPostNotificationWithUserInfo,
            NSAccessibilityPriorityHigh,
            NSAccessibilityPriorityKey,
            NSApp,
        )

        NSAccessibilityPostNotificationWithUserInfo(NSApp().mainWindow() or NSApp(),
                                                    NSAccessibilityAnnouncementRequestedNotification,
                                                    {NSAccessibilityAnnouncementKey: text[:500],
                                                     NSAccessibilityPriorityKey: NSAccessibilityPriorityHigh})
    except Exception:  # an announcement is a help: never a reason for the panel to fail
        pass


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


def text_height(field: NSTextField, width: float) -> float:
    """How tall a wrapping label has to be to show all of its text at this width."""
    return float(field.cell().cellSizeForBounds_(NSMakeRect(0, 0, width, 10_000)).height)


MENU_BAR_LEVELS = [0.82, 0.73, 0.43, 0.78, 0.36, 1.0, 0.75]  # "रोहित चव्हाण", spoken, in 7 parts (docs/brand)


def menu_bar_icon() -> NSImage:
    """SKIPPER's logo for the menu bar: his dot, then the waveform of "Rohit Chavan" spoken (docs/brand),
    as a template image, so macOS colours it for light and dark menu bars."""
    dot, bar, gap, tall = 6.0, 1.5, 1.2, 14.0
    width = 1 + dot + 2.4 + len(MENU_BAR_LEVELS) * (bar + gap) - gap + 1

    def draw(rect) -> bool:
        NSColor.blackColor().setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(1, 9 - dot / 2, dot, dot)).fill()
        x = 1 + dot + 2.4
        for v in MENU_BAR_LEVELS:
            h = tall * v
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(x, 9 - h / 2, bar, h), bar / 2, bar / 2).fill()
            x += bar + gap
        return True

    image = NSImage.imageWithSize_flipped_drawingHandler_((round(width), 18), False, draw)
    image.setTemplate_(True)
    image.setAccessibilityDescription_("SKIPPER")
    return image


class FirstClickButton(NSButton):
    """A button that works on the first click. The panel stays up while you use another app, and there an ordinary
    button's first click only brings the panel forward."""

    def acceptsFirstMouse_(self, event):
        return True


def symbol_button(name: str, tip: str, target, action: str, size: float = 0) -> NSButton:
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, tip)
    if size:
        image = image.imageWithSymbolConfiguration_(NSImageSymbolConfiguration.configurationWithPointSize_weight_(
            size, NSFontWeightRegular))
    b = FirstClickButton.buttonWithImage_target_action_(image, target, action)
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

class SkipperPanel(NSPanel):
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

    def mouseDown_(self, event):  # dragging the empty part of the panel moves it
        self.window().performWindowDragWithEvent_(event)


class Tint(NSView):
    """Over the glass, under everything else: dark enough to read on, with a thin bright edge."""

    def drawRect_(self, rect):
        b = self.bounds()
        r = min(RADIUS, b.size.height / 2)
        inset = NSMakeRect(b.origin.x + 0.5, b.origin.y + 0.5, b.size.width - 1, b.size.height - 1)
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(inset, r, r)
        color(TINT if getattr(self, "on_glass", False) and not reduce_transparency() else SOLID).setFill()
        path.fill()
        color(EDGE).setStroke()
        path.setLineWidth_(1)
        path.stroke()

    def mouseDown_(self, event):
        self.window().performWindowDragWithEvent_(event)


class Box(NSView):
    """The glass capsule you talk or type in (the text field, or the waveform, and the round button)."""

    def drawRect_(self, rect):
        if getattr(self, "compact", False):  # the panel itself is the capsule
            return
        b = self.bounds()
        inset = NSMakeRect(b.origin.x + 0.5, b.origin.y + 0.5, b.size.width - 1, b.size.height - 1)
        r = inset.size.height / 2
        path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(inset, r, r)
        color(FIELD_BG).setFill()
        path.fill()
        color(FIELD_EDGE).setStroke()
        path.setLineWidth_(1)
        path.stroke()


class OrbView(NSView):
    """The orb. Clicking it talks to him, or says you're done talking."""

    def initWithFrame_(self, frame):
        self = objc.super(OrbView, self).initWithFrame_(frame)
        if self is None:
            return None
        self.orb = orbs.Orb()
        self.on_click = None
        self.setAccessibilityElement_(True)
        self.setAccessibilityRole_("AXButton")
        self.setAccessibilityLabel_("Talk to SKIPPER")
        return self

    def drawRect_(self, rect):
        b, f = self.bounds(), self.orb.frame()
        cx, cy, full = b.size.width / 2, b.size.height / 2, min(b.size.width, b.size.height) / 2
        r = full * 0.8 * f.scale  # the rest is for the light around it

        def circle(x, y, size):
            return NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x - size, y - size, 2 * size, 2 * size))

        if f.glow > 0:
            # From the ball's edge out to nothing. (Drawn in a path, a gradient ends at its square's corners: a hard ring)
            NSGradient.alloc().initWithStartingColor_endingColor_(
                color((*orbs.VIOLET, 0.65 * f.glow)), color((*orbs.BLUE, 0.0))) \
                .drawFromCenter_radius_toCenter_radius_options_((cx, cy), r * 0.95, (cx, cy), full, 0)
        ball = circle(cx, cy, r)
        NSGradient.alloc().initWithStartingColor_endingColor_(color((52, 55, 66, 1.0)), color((7, 8, 12, 1.0))) \
            .drawInBezierPath_relativeCenterPosition_(ball, (0, 0.55))
        NSGraphicsContext.saveGraphicsState()
        ball.addClip()
        NSGraphicsContext.currentContext().setCompositingOperation_(_PLUS_LIGHTER)  # where colours cross they light up
        for ribbon in f.ribbons:
            path = NSBezierPath.bezierPath()
            for i, (x, y) in enumerate(ribbon.points):
                (path.lineToPoint_ if i else path.moveToPoint_)((cx + x * r, cy + y * r))
            path.closePath()
            color((*ribbon.color, ribbon.alpha)).setFill()
            path.fill()
        for s in f.spots:
            color((*s.color, s.alpha)).setFill()
            circle(cx + s.x * r, cy + s.y * r, s.r * r).fill()
        NSGraphicsContext.restoreGraphicsState()
        # the light on the glass, from above
        NSGradient.alloc().initWithStartingColor_endingColor_(color((255, 255, 255, 0.0)), color((255, 255, 255, 0.26))) \
            .drawInBezierPath_angle_(NSBezierPath.bezierPathWithOvalInRect_(
                NSMakeRect(cx - r * 0.66, cy + r * 0.30, r * 1.32, r * 0.62)), 90)
        color((255, 255, 255, 0.32)).setStroke()
        ball.setLineWidth_(max(0.8, r * 0.025))
        ball.stroke()

    def acceptsFirstMouse_(self, event):
        return True

    def mouseDown_(self, event):
        if self.on_click:
            self.on_click()

    def accessibilityPerformPress(self):
        if self.on_click:
            self.on_click()
        return True


class PanelUI(NSObject):
    """The view the controller talks to (see controller.View), and the windows."""

    def init(self):
        self = objc.super(PanelUI, self).init()
        if self is None:
            return None
        self.controller = None
        self.on_shortcut_change = None
        self.on_permissions = None  # menu bar icon > Permissions…
        self.on_brains = None  # > Brains… (Q8)
        self.on_memory = None  # > Memory… (#12)
        self.on_welcome = None  # > Welcome… (Q9)
        self.on_updates = None  # > Check for Updates… (Q10)
        self.voice = False  # his ears are on while he works (set by the controller)
        self._login = None  # (is it on?, turn it on or off) when running as SKIPPER.app
        self.shortcut = "ctrl+space"
        self._typing = False  # while he works, your keyboard is in his bar (you chose to type to him)
        self.state = "idle"
        self.request = ""
        self.reply: list[str] = []
        self.notes: deque[str] = deque(maxlen=2)
        self.progress_line = ""  # a download, updated in place under the notes
        self.suggestion = ""  # a next step's card (#16): its request, word for word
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
        p = SkipperPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, W, 120), style, NSBackingStoreBuffered, False)
        p.ui = self
        p.setLevel_(_PANEL_LEVEL)
        p.setCollectionBehavior_(_JOIN_SPACE)
        p.setOpaque_(False)
        p.setBackgroundColor_(NSColor.clearColor())
        p.setHasShadow_(True)
        p.setHidesOnDeactivate_(False)  # SKIPPER is never the active app; the panel must stay up anyway
        p.setReleasedWhenClosed_(False)
        p.setBecomesKeyOnlyIfNeeded_(False)
        if os.environ.get("SKIPPER_PANEL_IN_SCREENSHOTS") != "1":  # for taking pictures of the panel itself
            p.setSharingType_(_SHARING_NONE)
        self.panel = p
        bg = Background.alloc().initWithFrame_(NSMakeRect(0, 0, W, 120))
        p.setContentView_(bg)
        p.setAppearance_(NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua"))  # its buttons too
        self.glass = make_glass(bg.bounds())
        self.tint = Tint.alloc().initWithFrame_(bg.bounds())
        self.tint.on_glass = self.glass is not None
        for v in (self.glass, self.tint):
            if v is not None:
                v.setAutoresizingMask_(2 | 16)  # as wide and as tall as the panel
                bg.addSubview_(v)
        self.orb = OrbView.alloc().initWithFrame_(NSMakeRect(0, 0, ORB, ORB))
        self.orb.on_click = self._orb_clicked
        self.orb_timer = None
        self.name_label = label("SKIPPER", 11, DIM, NSFontWeightSemibold)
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
        f.setFont_(NSFont.systemFontOfSize_weight_(16, NSFontWeightSemibold))
        f.setFocusRingType_(1)  # none
        f.cell().setSendsActionOnEndEditing_(False)
        f.cell().setUsesSingleLineMode_(True)
        f.cell().setScrollable_(True)
        f.setTarget_(self)
        f.setAction_("submit:")
        f.setDelegate_(self)
        self.box.addSubview_(f)
        self._placeholder("Ask anything")
        self.mic_button = symbol_button("mic.circle.fill", "Talk", self, "mic:", 27)
        self.stop_button = symbol_button("stop.circle.fill", "Stop", self, "stop:", 27)
        self.yes_button = FirstClickButton.buttonWithTitle_target_action_("Yes", self, "yes:")
        self.no_button = FirstClickButton.buttonWithTitle_target_action_("No", self, "no:")
        self.carry_on_button = FirstClickButton.buttonWithTitle_target_action_("Carry on", self, "carryOn:")
        self.carry_on_button.setBezelColor_(NSColor.controlAccentColor())
        # While you talk: Done answers what you've said so far, Cancel drops it
        self.done_button = FirstClickButton.buttonWithTitle_target_action_("Done", self, "doneTalking:")
        self.done_button.setBezelColor_(NSColor.controlAccentColor())
        self.cancel_button = FirstClickButton.buttonWithTitle_target_action_("Cancel", self, "stop:")
        # A next step when a task ends (#16): exactly what Do it will ask him, and no key presses Do it
        self.next_label = label("", 13, (235, 240, 255, 1.0))
        self.do_it_button = FirstClickButton.buttonWithTitle_target_action_("Do it", self, "doIt:")
        self.not_now_button = FirstClickButton.buttonWithTitle_target_action_("Not now", self, "notNow:")
        self.never_button = FirstClickButton.buttonWithTitle_target_action_("Never for this", self, "neverThis:")
        # No key presses Yes (Return never says yes, above all to paying); Esc is No. Yes stands out from No.
        self.yes_button.setBezelColor_(NSColor.controlAccentColor())
        for v in (self.name_label, self.state_label, self.you_label, self.reply_label, self.notes_label,
                  self.box, self.orb, self.done_button, self.cancel_button, self.yes_button, self.no_button, self.carry_on_button, self.next_label,
                  self.do_it_button, self.not_now_button, self.never_button):
            bg.addSubview_(v)
        for v in (self.mic_button, self.stop_button):  # inside the capsule
            self.box.addSubview_(v)
        self.layout()

    @objc.python_method
    def _placeholder(self, text: str) -> None:
        attrs = {NSForegroundColorAttributeName: color(PLACEHOLDER),
                 NSFontAttributeName: NSFont.systemFontOfSize_weight_(16, NSFontWeightSemibold)}
        self.field.setPlaceholderAttributedString_(NSAttributedString.alloc().initWithString_attributes_(text, attrs))

    @objc.python_method
    def _build_status_item(self) -> None:
        item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
        item.button().setImage_(menu_bar_icon())
        item.button().setToolTip_("SKIPPER")
        menu = NSMenu.alloc().init()
        self.open_item = menu.addItemWithTitle_action_keyEquivalent_("Open SKIPPER", "toggle:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Settings…", "openSettings:", ",")
        menu.addItemWithTitle_action_keyEquivalent_("Activity…", "openActivity:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Memory…", "openMemory:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Brains…", "openBrains:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Welcome…", "openWelcome:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Check for Updates…", "checkUpdates:", "")
        menu.addItemWithTitle_action_keyEquivalent_("Permissions…", "permissions:", "")
        self.login_item = menu.addItemWithTitle_action_keyEquivalent_("Start at Login", "toggleLogin:", "")
        self.login_item.setHidden_(True)
        menu.addItem_(NSMenuItem.separatorItem())
        menu.addItemWithTitle_action_keyEquivalent_("Quit SKIPPER", "quit:", "q")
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
    def set_text_size(self, value: str) -> None:
        """Settings > Text size (Q16): what he says, what you said and the notes, bigger."""
        from .status import panel_fonts, text_scale

        sizes = panel_fonts(value)
        self.text_scale = text_scale(value)
        self.reply_label.setFont_(NSFont.systemFontOfSize_weight_(sizes["reply"], NSFontWeightRegular))
        self.notes_label.setFont_(NSFont.systemFontOfSize_weight_(sizes["notes"], NSFontWeightRegular))
        self.layout()

    @objc.python_method
    def layout(self) -> None:
        inner = W - 2 * PAD
        y = PAD
        # Nothing said yet, nothing going on: just the bar, with the orb in it
        suggesting = self.state == "idle" and bool(getattr(self, "suggestion", ""))
        compact = self.state == "idle" and not (self.you_label.stringValue() or self.reply_label.stringValue()
                                                or self.notes_label.stringValue() or suggesting)
        self.panel.contentView().compact = self.box.compact = compact
        asking, listening, idle = self.state == "asking", self.state == "listening", self.state == "idle"
        self.name_label.setHidden_(compact or listening)
        self.state_label.setHidden_(compact)
        scale = getattr(self, "text_scale", 1.0)  # Settings > Text size (Q16)
        for f in (self.state_label, self.you_label, self.notes_label):
            f.setAlignment_(NSTextAlignmentCenter if listening else NSTextAlignmentNatural)  # in the middle under the orb, or on the left
        self.you_label.setFont_(NSFont.systemFontOfSize_weight_(
            (20 if listening else PANEL_FONTS["you"]) * scale, NSFontWeightSemibold if listening else NSFontWeightRegular))
        self.you_label.setTextColor_(NSColor.whiteColor() if listening else color(DIM))
        if compact:
            self.orb.setFrame_(NSMakeRect(11, (INPUT_H + 10 - ORB) / 2, ORB, ORB))
        elif listening:  # the orb, big; what you're saying goes under it
            self.orb.setFrame_(NSMakeRect((W - ORB_BIG) / 2, y, ORB_BIG, ORB_BIG))
            y += ORB_BIG + 6
            self.state_label.setFrame_(NSMakeRect(PAD, y, inner, 16))
            y += 24
        else:
            self.orb.setFrame_(NSMakeRect(PAD - 4, y - 7, ORB, ORB))
            self.name_label.setFrame_(NSMakeRect(PAD + 36, y + 2, 62, 16))
            self.state_label.setFrame_(NSMakeRect(PAD + 98, y + 2, inner - 98, 16))
            y += 32
        self.orb.setAccessibilityLabel_("Done talking" if listening else "Talk to SKIPPER")
        self.orb.setToolTip_("Click when you're done talking" if listening else "Talk" if idle else "")
        for f in (self.you_label, self.reply_label, self.notes_label):
            h = min(self._height_of(f, inner), (220 if f is self.reply_label else 84 if listening else 40) * scale)
            if listening and (f is self.reply_label or f is self.you_label and not getattr(self, "heard_once", False)):
                h = 0  # the last request and its answer make room for this one
            f.setHidden_(h == 0)
            f.setFrame_(NSMakeRect(PAD, y, inner, h))
            if h:
                y += h + 6
        y += 2
        paused = self.state == "paused"
        box_w = inner  # the capsule; its round button on the right: the microphone, or Stop while he's busy
        button = INPUT_H - 10
        if compact:
            y, box_w = 5, W - 10
        if suggesting:  # the next step's card: what he'd do, then Do it, Not now, Never for this
            h = self._height_of(self.next_label, inner)
            self.next_label.setFrame_(NSMakeRect(PAD, y, inner, h))
            y += h + 4
            self.do_it_button.setFrame_(NSMakeRect(PAD, y + 2, 90, 30))
            self.not_now_button.setFrame_(NSMakeRect(PAD + 98, y + 2, 100, 30))
            self.never_button.setFrame_(NSMakeRect(PAD + 206, y + 2, 140, 30))
            y += 40
        for v in (self.next_label, self.do_it_button, self.not_now_button, self.never_button):
            v.setHidden_(not suggesting)
        self.never_button.setHidden_(not suggesting or getattr(self, "card_ready", False))
        if asking:  # Yes and No above the field, which stays: you can type "no, the red one"
            self.yes_button.setFrame_(NSMakeRect(PAD, y + 2, 90, 30))
            self.no_button.setFrame_(NSMakeRect(PAD + 98, y + 2, 90, 30))
            y += 40
        elif paused:  # your turn: Carry on above the field; Stop stays in the capsule
            self.carry_on_button.setFrame_(NSMakeRect(PAD, y + 2, 110, 30))
            y += 40
        self.box.setFrame_(NSMakeRect(5 if compact else PAD, y, box_w, INPUT_H))
        left = ORB + 16 if compact else 20  # the orb sits in the bar
        self.field.setFrame_(NSMakeRect(left, (INPUT_H - 22) / 2, box_w - left - button - 14, 22))
        self.box.setHidden_(listening)
        for v, x in ((self.cancel_button, W / 2 - 116), (self.done_button, W / 2 + 6)):
            v.setHidden_(not listening)
            v.setFrame_(NSMakeRect(x, y + 6, 110, 32))
        self.mic_button.setFrame_(NSMakeRect(box_w - button - 5, 5, button, button))
        self.stop_button.setFrame_(NSMakeRect(box_w - button - 5, 5, button, button))
        self.mic_button.setHidden_(not idle)
        self.stop_button.setHidden_(idle)
        self.carry_on_button.setHidden_(not paused)
        # Return carries on after you took over (never a yes). Set here: AppKit drops it when the panel lets go
        self.carry_on_button.setKeyEquivalent_("\r" if paused else "")
        self.done_button.setKeyEquivalent_("\r" if listening else "")  # Return: that's all I have to say
        self.yes_button.setHidden_(not asking)
        self.no_button.setHidden_(not asking)
        height = INPUT_H + 10 if compact else y + INPUT_H + PAD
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
        self._move_orb()

    # ---- the orb -------------------------------------------------------------------

    @objc.python_method
    def _move_orb(self) -> None:
        """Something changed: the orb moves until it's at rest again."""
        self._orb_mode()
        self.orb.setNeedsDisplay_(True)
        if self.orb_timer is None:
            self.orb_at = time.monotonic()
            self.orb_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1 / 30, self, "orbTick:", None, True)

    @objc.python_method
    def _orb_mode(self) -> None:
        before, now = self.orb.orb.mode, orbs.mode(self.state, bool(getattr(self.controller, "talking", False)))
        self.orb.orb.mode = now
        if before != now and orbs.SPEAKING in (before, now) and self.state in {"idle", "thinking"}:
            self.state_label.setStringValue_("Speaking\u2026" if now == orbs.SPEAKING else STATE_TEXT[self.state])

    def orbTick_(self, timer):
        """30 times a second while there's something to show, and never while the panel is hidden."""
        now = time.monotonic()
        orb, dt, self.orb_at = self.orb.orb, now - self.orb_at, now
        self._orb_mode()
        if reduce_motion():
            orb.snap()
        else:
            orb.step(dt)
        self.orb.setNeedsDisplay_(True)
        if orb.settled or not self.panel.isVisible():
            timer.invalidate()
            self.orb_timer = None

    @objc.python_method
    def _orb_clicked(self) -> None:
        if self.controller is None:
            return
        if self.state == "listening":
            self.controller.stop_listening()
        elif self.state == "idle":
            self.controller.listen()

    def doneTalking_(self, sender):
        if self.controller is not None:
            self.controller.stop_listening()

    # ---- the controller's view (any thread) ----------------------------------------

    @objc.python_method
    def set_state(self, state: str) -> None:
        def run() -> None:
            before, self.state = getattr(self, "state", "idle"), state
            self._status(before, state)
            if state == "listening":
                self.heard_once = False
            if state in {"idle", "listening"}:
                self._typing = False
            texts = VOICE_STATE_TEXT if getattr(self, "voice", False) else {}
            self.state_label.setStringValue_(texts.get(state) or STATE_TEXT.get(state, ""))
            working = state in {"acting", "guiding"}
            _ALLOW_KEY[0] = not working or self._typing
            # While he acts, clicks go through the panel to what's under it (the model can't see the
            # panel, so it may click there). Moving the mouse to it stops him anyway.
            self.panel.setIgnoresMouseEvents_(state == "acting")
            if working:
                self._hand_over()
            self.field.setEditable_(state != "listening")  # busy: what you type joins his task, or comes next
            self._show_placeholder()
            if state == "idle" and self.panel.isKeyWindow():
                self.panel.makeFirstResponder_(self.field)
            self.layout()

        on_main(run)

    @objc.python_method
    def _status(self, before: str, state: str) -> None:
        """The pill under the notch, the menu bar mark and his sounds (Q13, Q18): app/pill.py, app/status.py."""
        if state == "idle" and before != "idle" and getattr(self, "reply", None):
            announce(" ".join(self.reply))  # VoiceOver: his answer, once he's done (Q16)
        pill = getattr(self, "pill", None)
        if pill is None or before == state:
            return
        try:
            from .pill import update

            self.unseen_done = update(pill, self.status_item.button(), state, before, bool(self.panel.isVisible()),
                                      str(self.you_label.stringValue() or ""), getattr(self, "unseen_done", False),
                                      (getattr(getattr(self.controller, "cfg", None), "sounds", "on") or "on")
                                      .lower() != "off")  # Settings > Sounds, read each time
        except Exception:  # the pill is a help: never a reason for the panel to stop working
            pass

    @objc.python_method
    def seen(self) -> None:
        """You opened the panel: the pill and the menu bar's done mark go."""
        self.unseen_done = False
        if getattr(self, "pill", None) is not None:
            self.pill.hide()
            self.status_item.button().setTitle_("")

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
    def from_program(self, who: str, text: str) -> None:
        """A task a program sent over the bridge: shown with its name, and the panel comes up."""
        def run() -> None:
            self.reply = []
            self.notes.clear()
            self.you_label.setStringValue_(f"{who}: {text}")
            self.reply_label.setStringValue_("")
            self.notes_label.setStringValue_("")
            self.show()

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
            self.you_label.setStringValue_(f"{text} …")
            self.layout()

        on_main(run)

    @objc.python_method
    def her(self, sentence: str) -> None:
        def run() -> None:
            self.reply.append(sentence)
            text = " ".join(self.reply)
            self.reply_label.setStringValue_(text if len(text) < 700 else "… " + text[-700:])
            self.layout()  # (his voice starts about now: the orb moves with it)

        on_main(run)

    @objc.python_method
    def _show_notes(self) -> None:
        # What he did, ticked off ("✓ Opened Notes"); anything else he tells you, after a quiet dot
        lines = [n if n.startswith("\u2713") else f"\u00b7 {n}" for n in self.notes] + (
            [self.progress_line if self.progress_line.startswith("\u23f1") else f"↓ {self.progress_line}"]
            if self.progress_line else [])  # ⏱ the countdown before he carries on; ↓ a download
        self.notes_label.setStringValue_("\n".join(lines))
        self.layout()

    @objc.python_method
    def note(self, text: str) -> None:
        def run() -> None:
            self.notes.append(text)
            self._show_notes()

        on_main(run)

    @objc.python_method
    def progress(self, text: str) -> None:
        """One line that changes in place (his ears downloading); "" takes it away."""
        def run() -> None:
            self.progress_line = text
            self._show_notes()

        on_main(run)

    @objc.python_method
    def level(self, value: float) -> None:
        on_main(lambda: self.orb.orb.hear(value))

    @objc.python_method
    def suggest(self, text: str) -> None:
        """A next step's card when a task ends (#16), or "" to take it away: in the panel when it's open, in the
        pill under the notch when it isn't. Its buttons go to Controller.next_step."""
        def run() -> None:
            self.suggestion, self.card_ready = text, False
            self.do_it_button.setTitle_("Do it")
            self.next_label.setStringValue_(f"Next? {text}" if text else "")
            pill = getattr(self, "pill", None)
            if pill is not None and text and not self.panel.isVisible():
                pill.show(f"Next? {text}", ("Do it", "Not now", "Never for this"),
                          once={"Do it": lambda: self._next_step("do"), "Not now": lambda: self._next_step("not now"),
                                "Never for this": lambda: self._next_step("never")})
            elif pill is not None and not text and str(getattr(pill, "text", "")).startswith(("Next? ", "\u2713 ")):
                pill.hide()
            self.layout()

        on_main(run)

    @objc.python_method
    def ready(self, text: str) -> None:
        """What you asked him to prepare is ready (#16): the same card, with Show and Not now."""
        def run() -> None:
            self.suggestion, self.card_ready = text, True
            self.do_it_button.setTitle_("Show")
            self.next_label.setStringValue_(f"\u2713 {text}")
            pill = getattr(self, "pill", None)
            if pill is not None and not self.panel.isVisible():
                pill.show(f"\u2713 {text}", ("Show", "Not now"),
                          once={"Show": lambda: self._next_step("do"), "Not now": lambda: self._next_step("not now")})
            self.layout()

        on_main(run)

    @objc.python_method
    def _next_step(self, choice: str) -> None:
        self.suggestion = ""  # the card goes at once
        self.next_label.setStringValue_("")
        self.layout()
        c = self.controller
        if c is not None:  # off the main thread: Do it waits a moment for the task that offered it to close
            threading.Thread(target=lambda: c.next_step(choice), name="skipper-next-step", daemon=True).start()

    @objc.python_method
    def ask(self, question: str) -> None:
        button_only = "asking money" if money_risk(question) else "asking click" if click_only(question) else ""

        def run() -> None:
            announce(question)
            if button_only:  # only the Yes button spends money or does what can't be undone: don't say "say yes"
                texts = VOICE_STATE_TEXT if getattr(self, "voice", False) else STATE_TEXT
                self.state_label.setStringValue_(texts[button_only])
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
        """He is about to use your apps. Your keyboard goes back to your app, unless you are typing to
        him (Settings > Keep the keyboard in SKIPPER, or the shortcut while he works)."""
        typing_now = self.panel.isVisible() and self.field.currentEditor() is not None
        if self._typing or (self._keep_focus() and typing_now):
            self._take_keys()
        else:
            self._release()

    @objc.python_method
    def _take_keys(self) -> None:
        """Your keyboard to his bar, without taking the front from the app he works in: you type to him,
        and his keys go straight to that app (screen/hands.py)."""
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

    # The bar as his hands see it (any thread): see screen/hands.py.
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
            text = (f"Type to add to what he's doing, or \u201cstop\u201d \u00b7 {key} gives the keyboard back"
                    if self._typing else f"Working on it\u2026 {key} to type to him")
        elif self.state == "thinking":
            text = "Thinking\u2026 you can type what's next"
        elif self.state == "asking":
            text = "Or type: \u201cno, the red one\u201d \u00b7 Esc is No"
        elif self.state == "paused":
            text = "Type what to change, or Return to carry on"
        else:
            text = "Ask anything"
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
        self.seen()
        if self.state in {"acting", "guiding"}:  # in front, but the keyboard stays with your app
            self.panel.orderFrontRegardless()
            return
        self.panel.makeKeyAndOrderFront_(None)
        if self.state in {"idle", "asking"}:  # asking: your typing goes to the field, never to Yes
            self.panel.makeFirstResponder_(self.field)

    @objc.python_method
    def called(self) -> None:
        """You called him by name: the panel comes up, and the keyboard stays with your app."""
        def run() -> None:
            self.layout()
            self.seen()
            self.panel.orderFrontRegardless()

        on_main(run)

    @objc.python_method
    def toggle_panel(self) -> None:
        if self.state in {"acting", "guiding"}:  # the keyboard to his bar and back, without stopping him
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
        if c is not None and self.state == "asking":  # Esc is No (a second Esc while he works stops him)
            self.field.setStringValue_("")
            c.answer(False)
        elif c is not None and (c.busy or getattr(c, "talking", False)):  # he's still reading his answer out
            c.stop()
        elif self.field.stringValue():
            self.field.setStringValue_("")
        else:
            self.panel.orderOut_(None)

    # ---- actions (buttons, menu, text field) -----------------------------------------

    def submit_(self, sender):
        text = self.field.stringValue()
        if self.controller is not None and self.state == "paused" and not text.strip():
            self.controller.carry_on()  # Return on an empty field: carry on
            return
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

    def carryOn_(self, sender):
        if self.controller is not None:
            self.controller.carry_on()

    def doIt_(self, sender):
        self._next_step("do")

    def notNow_(self, sender):
        self._next_step("not now")

    def neverThis_(self, sender):
        self._next_step("never")

    def toggle_(self, sender):
        self.toggle_panel()

    def permissions_(self, sender):
        if self.on_permissions:
            self.on_permissions()

    def openMemory_(self, sender):
        if self.on_memory:
            self.on_memory()

    def openBrains_(self, sender):
        if self.on_brains:
            self.on_brains()

    def openWelcome_(self, sender):
        if self.on_welcome:
            self.on_welcome()

    def checkUpdates_(self, sender):
        if self.on_updates:
            self.on_updates()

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
        self._place_settings()
        self.settings_window.makeKeyAndOrderFront_(None)

    @objc.python_method
    def _place_settings(self, area=None) -> None:
        """Center the settings window on the display you're using, no taller than its free space
        (below the menu bar, above the Dock). What doesn't fit scrolls."""
        win = self.settings_window
        area = area or _pointer_screen().visibleFrame()
        full = win.frameRectForContentRect_(NSMakeRect(0, 0, SETTINGS_W, self.settings_height)).size
        h = min(full.height, area.size.height - 2 * SETTINGS_MARGIN)
        x = area.origin.x + (area.size.width - full.width) / 2
        y = area.origin.y + (area.size.height - h) / 2  # Cocoa counts up from the bottom
        win.setFrame_display_(NSMakeRect(x, y, full.width, h), True)
        win.contentView().documentView().scrollPoint_((0, 0))  # the first setting at the top

    @objc.python_method
    def _build_settings(self) -> NSWindow:
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, SETTINGS_W, 100))
        self.popups = {}
        y = 24
        home = self.controller.cfg.home if self.controller is not None else None
        voices = mac_voices_or_none()
        firsts = {part[0].field: title for title, part in SECTIONS}
        for s in (s for _, part in SECTIONS for s in part):
            s = with_your_voices(with_your_modes(s, home) if home is not None else s, voices)
            if s.field in firsts:
                y = self._section(view, firsts[s.field], y)
            name = label(s.label, 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
            name.setTextColor_(NSColor.labelColor())
            name.setAlignment_(2)  # right
            name_h = text_height(name, 150)  # a long name ("Keep the keyboard in SKIPPER") takes two lines
            name.setFrame_(NSMakeRect(20, y + 3, 150, name_h))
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
                h = text_height(note, SETTINGS_NOTE_W)  # as many lines as the note needs
                note.setFrame_(NSMakeRect(186, y + 29, SETTINGS_NOTE_W, h))
                view.addSubview_(note)
                y += max(29 + h, 3 + name_h) + 10
            else:
                y += max(44, 3 + name_h + 10)
            if s.field == "hands_free":  # what he listens for
                y = self._wake_word_row(view, y)
            if s.field == "control":  # where Full access applies, under it
                y = self._apps_row(view, y)
        y = self._section(view, "You and your data", y)
        for title, action, text in (("About you", "editAbout:", "Edit…"),
                                    ("Custom instructions", "editInstructions:", "Edit…"),
                                    ("Memory", "resetMemory:", "Reset SKIPPER's memory…"),
                                    ("History", "deleteHistory:", "Delete SKIPPER's history…")):
            name = label(title, 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
            name.setTextColor_(NSColor.labelColor())
            name.setAlignment_(2)
            name.setFrame_(NSMakeRect(20, y + 4, 150, 20))
            view.addSubview_(name)
            b = NSButton.buttonWithTitle_target_action_(text, self, action)
            b.setFrame_(NSMakeRect(180, y, 220, 30))
            view.addSubview_(b)
            y += 48
        where = label("Saved in ~/.skipper/.env, so `skipper` in a terminal uses them too.", 11)
        where.setTextColor_(NSColor.secondaryLabelColor())
        where.setFrame_(NSMakeRect(20, y, 520, 18))
        view.addSubview_(where)
        height = y + 18 + 22
        view.setFrame_(NSMakeRect(0, 0, SETTINGS_W, height))
        self.settings_height = height
        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, 0, SETTINGS_W, height))
        scroll.setHasVerticalScroller_(True)
        scroll.setAutohidesScrollers_(True)
        scroll.setDrawsBackground_(False)
        scroll.setDocumentView_(view)
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, SETTINGS_W, height), _STYLE_TITLED | _STYLE_CLOSABLE | _STYLE_RESIZABLE,
            NSBackingStoreBuffered, False)
        win.setTitle_("SKIPPER Settings")
        win.setReleasedWhenClosed_(False)
        win.setLevel_(_FLOATING_LEVEL)
        win.setContentView_(scroll)
        win.setContentMinSize_((SETTINGS_W, 200))  # taller or shorter, never wider
        win.setContentMaxSize_((SETTINGS_W, height))
        return win

    @objc.python_method
    def _section(self, view, title: str, y: float) -> float:
        """A part's heading."""
        head = label(title, 15, (255, 255, 255, 1.0), NSFontWeightSemibold)
        head.setTextColor_(NSColor.labelColor())
        y += 0 if y <= 24 else 12
        head.setFrame_(NSMakeRect(24, y, SETTINGS_W - 48, 20))
        view.addSubview_(head)
        return y + 34

    @objc.python_method
    def _wake_word_row(self, view, y: float) -> float:
        """Wake word: a box you type a name into (Return, or leaving the box, saves it)."""
        name = label("Wake word", 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
        name.setTextColor_(NSColor.labelColor())
        name.setAlignment_(2)
        name.setFrame_(NSMakeRect(20, y + 4, 150, 20))
        view.addSubview_(name)
        box = NSTextField.alloc().initWithFrame_(NSMakeRect(186, y + 1, 200, 24))
        box.setPlaceholderString_(DEFAULT_WAKE_WORD.title())
        box.setTarget_(self)
        box.setAction_("wakeWordChanged:")
        box.cell().setSendsActionOnEndEditing_(True)
        box.setAccessibilityLabel_("Wake word")
        view.addSubview_(box)
        self.wake_box = box
        note = label(WAKE_WORD_NOTE, 11)
        note.setTextColor_(NSColor.secondaryLabelColor())
        h = text_height(note, SETTINGS_NOTE_W)
        note.setFrame_(NSMakeRect(186, y + 31, SETTINGS_NOTE_W, h))
        view.addSubview_(note)
        return y + 31 + h + 12

    @objc.python_method
    def _apps_row(self, view, y: float) -> float:
        """Full access only in: a box of app names (Return, or leaving the box, saves it)."""
        name = label("Full access only in", 13, (255, 255, 255, 1.0), NSFontWeightSemibold)
        name.setTextColor_(NSColor.labelColor())
        name.setAlignment_(2)
        name.setFrame_(NSMakeRect(20, y + 4, 150, 20))
        view.addSubview_(name)
        box = NSTextField.alloc().initWithFrame_(NSMakeRect(186, y + 1, 338, 24))
        box.setPlaceholderString_("Every app")
        box.setTarget_(self)
        box.setAction_("appsChanged:")
        box.cell().setSendsActionOnEndEditing_(True)
        box.setAccessibilityLabel_("Full access only in these apps")
        view.addSubview_(box)
        self.apps_box = box
        note = label(FULL_ACCESS_APPS_NOTE, 11)
        note.setTextColor_(NSColor.secondaryLabelColor())
        h = text_height(note, SETTINGS_NOTE_W)
        note.setFrame_(NSMakeRect(186, y + 31, SETTINGS_NOTE_W, h))
        view.addSubview_(note)
        return y + 31 + h + 12

    def appsChanged_(self, sender):
        apps = clean_app_list(str(sender.stringValue()))
        sender.setStringValue_(apps)
        if apps != (self.controller.cfg.full_access_apps or ""):
            self.controller.update("full_access_apps", apps)
            self.note(f"Full access only in {apps}" if apps else "Full access in every app")

    def wakeWordChanged_(self, sender):
        word, problem = clean_wake_word(str(sender.stringValue()))
        current = self.controller.cfg.wake_word or DEFAULT_WAKE_WORD
        if problem:
            sender.setStringValue_(current.title())
            self._alert("Pick another wake word", problem)
            return
        word = word or DEFAULT_WAKE_WORD
        sender.setStringValue_(word.title())
        if word != current:
            self.controller.update("wake_word", word)
            self.note(f"Wake word: \u201c{word.title()}\u201d. Say \u201c{word.title()}, \u2026\u201d")

    @objc.python_method
    def _sync_settings(self) -> None:
        cfg = self.controller.cfg
        if getattr(self, "wake_box", None) is not None:
            self.wake_box.setStringValue_((cfg.wake_word or DEFAULT_WAKE_WORD).title())
        if getattr(self, "apps_box", None) is not None:
            self.apps_box.setStringValue_(cfg.full_access_apps or "")
        for field, (pop, s) in self.popups.items():
            values = [v for _, v in s.choices]
            current = shown_choice(s, getattr(cfg, field, ""))
            if current is not None:
                pop.selectItemAtIndex_(values.index(current))
            elif field in {"stt", "mode"}:  # OpenAI or Groq, chosen in .env, or a mode made just now: none of these
                pop.selectItemAtIndex_(-1)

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
                    self.open_item.setTitle_(f"Open SKIPPER  ({shortcut_label(value)})")
                self.controller.update(field, value)
                if field == "text_size":
                    self.set_text_size(value)

    @objc.python_method
    def _text_window(self, title: str, hint: str, buttons: tuple[tuple[str, str], ...], editable: bool = True):
        """A window with a line on top and a box of text below. (the window, its hint, its text)"""
        win = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(0, 0, 520, 360), _STYLE_TITLED | _STYLE_CLOSABLE, NSBackingStoreBuffered, False)
        win.setTitle_(title)
        win.setReleasedWhenClosed_(False)
        win.setLevel_(_FLOATING_LEVEL)
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 520, 360))
        win.setContentView_(view)
        top = label(hint, 12)
        top.setTextColor_(NSColor.secondaryLabelColor())
        top.setFrame_(NSMakeRect(20, 14, 480, 34))
        view.addSubview_(top)
        scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(20, 54, 480, 246))
        scroll.setHasVerticalScroller_(True)
        scroll.setBorderType_(2)
        text = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 0, 480, 246))
        text.setFont_(NSFont.systemFontOfSize_(13))
        text.setRichText_(False)
        text.setEditable_(editable)
        scroll.setDocumentView_(text)
        view.addSubview_(scroll)
        x = 500
        for i, (name, action) in enumerate(buttons):  # from the right; Return presses the first
            b = NSButton.buttonWithTitle_target_action_(name, self, action)
            if i == 0:
                b.setKeyEquivalent_("\r")
            x -= 90
            b.setFrame_(NSMakeRect(x, 312, 90, 30))
            x -= 6
            view.addSubview_(b)
        return win, top, text

    @objc.python_method
    def _front(self, win) -> None:
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        win.center()
        win.makeKeyAndOrderFront_(None)

    def editInstructions_(self, sender):
        if self.instructions_window is None:
            self.instructions_window, _, self.instructions_text = self._text_window(
                "Custom instructions", "How SKIPPER should behave, in your words. For example: \"Keep answers to one "
                "sentence. Call me Rohit. Use Chrome, not Safari.\"",
                (("Save", "saveInstructions:"), ("Cancel", "closeInstructions:")))
        self.instructions_text.setString_(self.controller.instructions())
        self._front(self.instructions_window)

    def saveInstructions_(self, sender):
        self.controller.set_instructions(str(self.instructions_text.string()))
        self.instructions_window.orderOut_(None)

    def closeInstructions_(self, sender):
        self.instructions_window.orderOut_(None)

    def editAbout_(self, sender):
        if getattr(self, "about_window", None) is None:
            self.about_window, _, self.about_text = self._text_window(
                "About you", "Who you are and what you do, so his answers fit. It goes to the brain with each request, "
                "except in Private mode. No passwords or ID numbers.",
                (("Save", "saveAbout:"), ("Cancel", "closeAbout:")))
        self.about_text.setString_(self.controller.about())
        self._front(self.about_window)

    def saveAbout_(self, sender):
        left = self.controller.set_about(str(self.about_text.string()))
        self.about_window.orderOut_(None)
        if left:
            self._alert("Some lines weren't saved", "They looked like a card, ID or bank number, or a code.")

    def closeAbout_(self, sender):
        self.about_window.orderOut_(None)

    @objc.python_method
    def show_text(self, title: str, text: str) -> None:
        """What he prepared (#16), in a window of its own: the panel has room for a few lines only."""
        def run() -> None:
            if getattr(self, "reader_window", None) is None:
                self.reader_window, self.reader_hint, self.reader_text = self._text_window(
                    "SKIPPER", "", (("Copy", "copyReader:"), ("Close", "closeReader:")), editable=False)
            self.reader_hint.setStringValue_(title)
            self.reader_text.setString_(text)
            self._front(self.reader_window)

        on_main(run)

    def copyReader_(self, sender):
        from AppKit import NSPasteboard

        board = NSPasteboard.generalPasteboard()
        board.clearContents()
        board.setString_forType_(str(self.reader_text.string()), "public.utf8-plain-text")

    def closeReader_(self, sender):
        self.reader_window.orderOut_(None)

    # ---- the Activity window: now, coming up, finished today (#11, with #7's Undo) ----------------------

    @objc.python_method
    def show_activity(self) -> None:
        """"Show me your activity", from his thread."""
        on_main(lambda: self.openActivity_(None))

    def openActivity_(self, sender):
        if self.controller is None:
            return
        if getattr(self, "activity_window", None) is None:
            self.activity_window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(0, 0, ACTIVITY_W, 420), _STYLE_TITLED | _STYLE_CLOSABLE | _STYLE_RESIZABLE,
                NSBackingStoreBuffered, False)
            self.activity_window.setTitle_("Activity")
            self.activity_window.setReleasedWhenClosed_(False)
            self.activity_window.setLevel_(_FLOATING_LEVEL)
            self.activity_window.setContentMinSize_((ACTIVITY_W, 160))
            self.activity_open = set()  # the finished tasks whose steps you asked to see
        self.activity_shown = None
        self._fill_activity()
        full = self.activity_window.contentView().documentView().frame().size.height
        self.activity_window.setContentSize_((ACTIVITY_W, min(max(full, 160), 560)))
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.activity_window.center()
        self.activity_window.makeKeyAndOrderFront_(None)
        if getattr(self, "activity_timer", None) is None:
            self.activity_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1.0, self, "refreshActivity:", None, True)

    def refreshActivity_(self, timer):
        """Once a second while the window is open; drawn again only when something changed."""
        if not self.activity_window.isVisible() and not self.activity_window.isMiniaturized():
            timer.invalidate()
            self.activity_timer = None
            return
        self._fill_activity()

    @objc.python_method
    def _fill_activity(self) -> None:
        try:
            activity = self.controller.activity()
        except Exception as e:  # keep what's shown: the next second tries again
            if self.controller.log:
                self.controller.log(f"activity: {type(e).__name__}: {e}")
            activity = getattr(self, "activity_shown", None) or Activity()
        if activity == getattr(self, "activity_shown", None):
            return
        self.activity_shown = activity
        self._draw_activity(activity)

    @objc.python_method
    def _draw_activity(self, activity) -> None:
        """Three parts: now (Stop), coming up (Cancel, Pause, Resume) and today's finished tasks (Undo)."""
        self.activity_buttons = []  # what each button does, by its tag
        view = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, ACTIVITY_W, 100))
        grey, black = NSColor.secondaryLabelColor(), NSColor.labelColor()
        text_x, text_w = 72, ACTIVITY_W - 72 - 160

        def put(text, y, size=13, x=text_x, w=text_w, tint=black, weight=NSFontWeightRegular) -> float:
            f = label(text, size, weight=weight)
            f.setTextColor_(tint)
            h = max(18, text_height(f, w))
            f.setFrame_(NSMakeRect(x, y, w, h))
            view.addSubview_(f)
            return h

        def button(title, y, about, do) -> None:
            b = NSButton.buttonWithTitle_target_action_(title, self, "activityButton:")
            b.setFrame_(NSMakeRect(ACTIVITY_W - 150, y - 5, 134, 28))
            b.setTag_(len(self.activity_buttons))
            b.setAccessibilityLabel_(f"{title}: {about}")
            view.addSubview_(b)
            self.activity_buttons.append(do)

        def heading(text, y) -> float:
            return y + put(text, y, 12, x=16, w=ACTIVITY_W - 32, tint=grey, weight=NSFontWeightSemibold) + 8

        def step_row(s, y) -> float:
            h = put(s.what, y, 12, x=text_x + 12, w=text_w - 12, tint=grey if s.state == "undone" else black)
            if s.state == "undo":
                button(s.undo_label, y, s.what, lambda: self.note(self.controller.undo_step(s.id)))
            elif s.state == "undone":
                put("Taken back", y, 12, x=ACTIVITY_W - 150, w=134, tint=grey)
            return y + h + 10

        y = heading("Now", 16)
        now = activity.now
        if now is None:
            y += put("Nothing running.", y, x=16, w=ACTIVITY_W - 32, tint=grey) + 14
        else:
            who = f"  (for {now.by})" if now.by else ""
            put(now.since, y, 12, x=16, w=50, tint=grey)
            button("Stop", y, now.text or now.state, self.controller.stop)
            y += put((now.text or now.state) + who, y, weight=NSFontWeightSemibold) + 4
            if now.text:
                y += put(now.state, y, 12, tint=grey) + 4
            for what in now.steps[-5:]:
                y += put(what, y, 12, x=text_x + 12, w=text_w - 12) + 4
            y += 10

        if activity.waiting:
            y = heading("Coming up", y + 4)
            for w in activity.waiting:
                button(w.button, y, w.text, lambda w=w: self.controller.stop_waiting(w.kind, w.key))
                y += put(w.text, y, x=16, w=ACTIVITY_W - 32 - 150) + 2
                y += put(w.when, y, 12, x=16, w=ACTIVITY_W - 32 - 150, tint=grey) + 12

        y = heading("Finished today", y + 4)
        if not activity.finished:
            y += put("Nothing yet. Tasks he does show here, and steps he can take back get a button.", y, x=16,
                     w=ACTIVITY_W - 32, tint=grey) + 14
        for f in activity.finished:
            put(f.time, y, 12, x=16, w=50, tint=grey)
            who = f"  (for {f.by})" if f.by else ""
            if not f.text:  # a step that isn't part of a task
                y = step_row(f.steps[0], y) + 4
                continue
            shown = len(f.steps) <= ACTIVITY_SHOWN or f.id in self.activity_open
            if len(f.steps) > ACTIVITY_SHOWN:
                button("Hide steps" if shown else f"Show {len(f.steps)} steps", y, f.text,
                       lambda f=f: self.activity_open.symmetric_difference_update({f.id}))
            y += put(f.text + who, y, weight=NSFontWeightSemibold) + 2
            y += put(f.result, y, 12, tint=grey) + 8
            for s in f.steps if shown else ():
                y = step_row(s, y)
            y += 6

        y += put("Kept in ~/.skipper/journal.jsonl, on this Mac only. Files he moved to the Trash, copies he kept "
                 "before changing a file, and drafts (~/.skipper/drafts.md) are in his folder too.", y + 6, 11, x=16,
                 w=ACTIVITY_W - 32, tint=grey) + 24
        view.setFrame_(NSMakeRect(0, 0, ACTIVITY_W, y))
        old = self.activity_window.contentView()
        at = old.contentView().bounds().origin if isinstance(old, NSScrollView) else (0, 0)
        scroll = NSScrollView.alloc().initWithFrame_(old.frame())
        scroll.setHasVerticalScroller_(True)
        scroll.setAutohidesScrollers_(True)
        scroll.setDrawsBackground_(False)
        scroll.setDocumentView_(view)
        self.activity_window.setContentView_(scroll)
        view.scrollPoint_(at)  # where you had scrolled to

    def activityButton_(self, sender):
        i = int(sender.tag())
        if not 0 <= i < len(getattr(self, "activity_buttons", [])):
            return
        self.activity_buttons[i]()
        self.activity_shown = None  # drawn again now, whatever changed
        self._fill_activity()

    def resetMemory_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Reset SKIPPER's memory?")
        alert.setInformativeText_("He forgets everything he remembered about you. A copy is kept in "
                                  "~/.skipper/memory.json.bak.")
        alert.addButtonWithTitle_("Reset")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() == 1000:  # the first button
            n = self.controller.reset_memory()
            self._alert("Memory reset", f"He forgot {n} thing{'s' if n != 1 else ''}.")

    def deleteHistory_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Delete SKIPPER's history?")
        alert.setInformativeText_("What you asked and what he did is deleted from this Mac, and those steps can't be "
                                  "undone any more. What he remembers about you, and your routines, stay. What you "
                                  "already sent to ChatGPT, Claude or Sarvam isn't changed by this.")
        alert.addButtonWithTitle_("Delete")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() != 1000:  # the first button
            return
        if not self.controller.delete_history():
            self._alert("Not while he's working", "Stop him or let him finish, then try again.")
            return
        self.reply = []
        self.notes.clear()
        for f in (self.you_label, self.reply_label, self.notes_label):
            f.setStringValue_("")
        self.layout()

    @objc.python_method
    def _alert(self, title: str, text: str) -> None:
        a = NSAlert.alloc().init()
        a.setMessageText_(title)
        a.setInformativeText_(text)
        a.runModal()


class FlippedView(NSView):
    def isFlipped(self):
        return True
