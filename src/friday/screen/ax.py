"""What is under a click, through macOS Accessibility, and acting on it without the pointer.

    find_target(ax, x, y)   the button, link, menu item or text field a click at (x, y) is for,
                            with its real label ("Send", "Place order")
    ax.press(el)            press it, the pointer stays where you left it
    ax.focus(el)            put the cursor in a one-line text field, the same way
    ax.focused()            the field the keys go to now, with its label ("Password", "Enter OTP"),
                            so she never types into a password, OTP or PIN field

Apps that don't describe themselves to Accessibility (games, some web pages) get an ordinary click.
Needs the same Accessibility permission as clicking. Text in fields is never read: only labels.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

# What a single left click on these does is what AXPress does.
PRESS_ROLES = {"AXButton", "AXMenuItem", "AXMenuBarItem", "AXCheckBox", "AXRadioButton", "AXLink",
               "AXPopUpButton", "AXMenuButton", "AXDisclosureTriangle", "AXDockItem"}
# One-line fields: a click there only puts the cursor in it. (In a text area, where the click lands
# in the text matters, so those get a real click.)
FOCUS_ROLES = {"AXTextField", "AXComboBox"}
TEXT_ROLES = FOCUS_ROLES | {"AXTextArea"}
# A click on text inside one of these is on an item of a list (a mail, a file), not on a button.
LIST_ROLES = {"AXRow", "AXCell", "AXOutlineRow"}
# Looking further up than these finds the whole window, not what you clicked.
_TOP_ROLES = {"AXWindow", "AXApplication", "AXWebArea", "AXSheet", "AXScrollArea", "AXTable", "AXOutline",
              "AXList", "AXBrowser"}
ROLE_NAMES = {
    "AXButton": "button", "AXMenuItem": "menu item", "AXMenuBarItem": "menu", "AXCheckBox": "checkbox",
    "AXRadioButton": "option", "AXLink": "link", "AXPopUpButton": "pop-up menu", "AXMenuButton": "menu button",
    "AXDisclosureTriangle": "disclosure triangle", "AXDockItem": "Dock icon", "AXTextField": "text field",
    "AXComboBox": "combo box", "AXTextArea": "text area", "AXStaticText": "text", "AXImage": "image",
    "AXRow": "row", "AXCell": "cell", "AXTab": "tab", "AXSlider": "slider",
}
MAX_UP = 4  # parents to look through: the text inside a button, the image inside a link


@dataclass
class Element:
    role: str
    title: str = ""  # the label you see or a screen reader reads; never the text typed in a field
    subrole: str = ""
    pid: int = 0
    actions: tuple[str, ...] = ()
    ref: object = None  # the AXUIElement
    in_window: bool = True  # False for the menu bar and the Dock
    editable: bool = True  # its text can be typed in (a file name in Finder's list view is a text field that can't)
    in_list: bool = False  # inside a row or cell of a list or table: a mail's subject, not a button

    @property
    def secure(self) -> bool:
        """A password field: macOS hides what is typed in it."""
        return self.subrole == "AXSecureTextField"

    @property
    def pressable(self) -> bool:
        return self.role in PRESS_ROLES and "AXPress" in self.actions

    @property
    def focusable(self) -> bool:
        """A field to type in: putting the cursor there is all a click does. A text field you can't type in
        (Finder's file names) gets a real click, which selects the file."""
        return self.role in FOCUS_ROLES and self.editable

    def describe(self) -> str:
        """'the "Send" button', 'a text field', '"Inbox"'."""
        kind = "password field" if self.subrole == "AXSecureTextField" else ROLE_NAMES.get(self.role, "")
        if self.title and kind:
            return f'the "{self.title}" {kind}'
        if self.title:
            return f'"{self.title}"'
        return f"a {kind}" if kind else "something without a label"


def clean_label(text: object, limit: int = 60) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def find_target(ax, x: float, y: float, own_pid: int) -> Element | None:
    """The element a click at (x, y) is meant for: the nearest pressable or focusable element at or
    above the deepest one there, else that deepest one (for its label). None over FRIDAY's own
    windows, over nothing, or when Accessibility can't tell."""
    first = ax.element_at(x, y)
    if first is None or first.pid == own_pid:
        return None
    el: Element | None = first
    for _ in range(MAX_UP + 1):
        if el is None or el.role in _TOP_ROLES:
            break
        if el.pressable or el.focusable:
            if not el.title and first.title and first is not el:
                el.title = first.title  # an icon button labelled by the text inside it
            return el
        if el.role in LIST_ROLES:
            first.in_list = True
        el = ax.parent(el)
    return first


class MacAX:  # pragma: no cover - needs macOS, Accessibility permission and apps on screen
    """macOS Accessibility through PyObjC (pyobjc-framework-ApplicationServices)."""

    CANNOT_COMPLETE = -25204  # the app was busy opening what the press opened (a sheet, a dialog)

    def __init__(self, timeout_s: float = 1.0) -> None:
        import ApplicationServices as A

        self.A = A
        self.system = A.AXUIElementCreateSystemWide()
        A.AXUIElementSetMessagingTimeout(self.system, timeout_s)
        self.own_pids = {os.getpid()}  # FRIDAY: her bar can hold your keyboard without being the app in front

    def trusted(self) -> bool:
        return bool(self.A.AXIsProcessTrusted())

    def _attr(self, ref, name: str):
        err, value = self.A.AXUIElementCopyAttributeValue(ref, name, None)
        return value if err == 0 else None

    def _element(self, ref) -> Element:
        role = str(self._attr(ref, "AXRole") or "")
        subrole = str(self._attr(ref, "AXSubrole") or "")
        title = ""
        names = ("AXTitle", "AXDescription", "AXHelp") + (("AXPlaceholderValue",) if role in TEXT_ROLES else ())
        for name in names:
            title = clean_label(self._attr(ref, name))
            if title:
                break
        if not title and role in TEXT_ROLES:  # a web form's <label for=...>: the text beside the field
            beside = self._attr(ref, "AXTitleUIElement")
            if beside is not None:
                value = self._attr(beside, "AXValue") or self._attr(beside, "AXTitle")
                title = clean_label(value) if isinstance(value, str) else ""
        if not title and role in {"AXStaticText", "AXButton", "AXMenuButton", "AXPopUpButton"}:
            value = self._attr(ref, "AXValue")  # a label's own text; never a text field's contents
            title = clean_label(value) if isinstance(value, str) else ""
        err, pid = self.A.AXUIElementGetPid(ref, None)
        err2, actions = self.A.AXUIElementCopyActionNames(ref, None)
        editable = True
        if role in FOCUS_ROLES:
            err3, settable = self.A.AXUIElementIsAttributeSettable(ref, "AXValue", None)
            editable = err3 == 0 and bool(settable)
        return Element(role, title, subrole, int(pid) if err == 0 else 0,
                       tuple(str(a) for a in (actions or ())) if err2 == 0 else (), ref,
                       in_window=self._attr(ref, "AXWindow") is not None, editable=editable)

    def element_at(self, x: float, y: float) -> Element | None:
        err, ref = self.A.AXUIElementCopyElementAtPosition(self.system, float(x), float(y), None)
        return self._element(ref) if err == 0 and ref is not None else None

    def parent(self, el: Element) -> Element | None:
        ref = self._attr(el.ref, "AXParent")
        return self._element(ref) if ref is not None else None

    def focused(self) -> Element | None:
        """The field (or other element) the keys go to in the app she works in: its role and label, never
        its text. While you type to her, her bar has the keyboard, so ask that app, not the whole system."""
        ref = None
        pid = self.front_pid()
        if pid:
            app = self.A.AXUIElementCreateApplication(pid)
            self.A.AXUIElementSetMessagingTimeout(app, 1.0)
            ref = self._attr(app, "AXFocusedUIElement")
        if ref is None:
            ref = self._attr(self.system, "AXFocusedUIElement")
        if ref is None:
            return None
        el = self._element(ref)
        return None if el.pid in self.own_pids else el

    def front_pid(self) -> int:
        """The app in front, read live (NSWorkspace's answer goes stale without a run loop, and a busy app
        may not answer Accessibility). While you type to her, her bar has the keyboard, but the app she
        works in is still the one in front."""
        app = self._attr(self.system, "AXFocusedApplication")
        if app is not None:
            err, pid = self.A.AXUIElementGetPid(app, None)
            if err == 0 and pid and int(pid) not in self.own_pids:
                return int(pid)
        from .macos import front_pid

        return front_pid()

    def bring_forward(self, el: Element) -> bool:
        """A real click on a window in the back brings its app and window to the front; do the same, so
        the keys she types next go there. False if macOS wouldn't, and then the caller clicks for real.
        (Not for the menu bar, the Dock or an open menu: those have no window, and raising one closes menus.)"""
        if not el.in_window or not el.pid:
            return True
        window = self._attr(el.ref, "AXWindow")
        if self.front_pid() != el.pid:
            app = self.A.AXUIElementCreateApplication(el.pid)
            self.A.AXUIElementSetAttributeValue(app, "AXFrontmost", True)
        if window is not None and self._attr(window, "AXMain") is False:
            self.A.AXUIElementPerformAction(window, "AXRaise")
            self.A.AXUIElementSetAttributeValue(window, "AXMain", True)
        deadline = time.monotonic() + 0.8
        while time.monotonic() < deadline:
            if self.front_pid() == el.pid:
                return True
            time.sleep(0.05)
        return False

    def press(self, el: Element) -> bool:
        if not self.bring_forward(el):
            return False
        err = self.A.AXUIElementPerformAction(el.ref, "AXPress")
        return err in (0, self.CANNOT_COMPLETE)

    def focus(self, el: Element) -> bool:
        if not self.bring_forward(el):
            return False
        return self.A.AXUIElementSetAttributeValue(el.ref, "AXFocused", True) == 0
