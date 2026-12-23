"""A see-through, click-through window that never takes focus (macOS).

Used by the pointer (overlay.py) and her on-screen replies (caption.py). It
is a non-activating NSPanel, the kind tooltips use: borderless, clear
background, above normal windows on every Space, ignores the mouse. The
picture is a PNG drawn with Pillow. AppKit is reached through the
Objective-C runtime with ctypes, so no extra packages are needed.

Only call this from a helper process's main thread, never from FRIDAY itself.
"""

from __future__ import annotations

import ctypes
import ctypes.util

from .macos import CGPoint, CGRect, CGSize, display_size

_vp = ctypes.c_void_p


SHARING_NONE = 0  # NSWindowSharingNone: left out of the screenshots she takes


class FloatingPanel:  # pragma: no cover - needs a display
    def __init__(self, hidden_from_screenshots: bool = True) -> None:
        self._objc = objc = ctypes.CDLL(ctypes.util.find_library("objc"))
        ctypes.CDLL(ctypes.util.find_library("AppKit"))  # loads the AppKit classes
        objc.objc_getClass.restype = _vp
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = _vp
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        self._addr = ctypes.cast(objc.objc_msgSend, _vp).value

        send, send_ptr, send_long, send_bool = self._send(_vp), self._send(_vp, _vp), \
            self._send(_vp, ctypes.c_long), self._send(None, ctypes.c_bool)
        init_panel = self._send(_vp, CGRect, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_bool)

        app = send(self._cls("NSApplication"), self._sel("sharedApplication"))
        send_long(app, self._sel("setActivationPolicy:"), 1)  # accessory: no Dock icon, never activated here

        borderless, nonactivating = 0, 1 << 7
        rect = CGRect(CGPoint(0, 0), CGSize(10, 10))
        panel = init_panel(send(self._cls("NSPanel"), self._sel("alloc")),
                           self._sel("initWithContentRect:styleMask:backing:defer:"),
                           rect, borderless | nonactivating, 2, False)
        send_bool(panel, self._sel("setOpaque:"), False)
        send_ptr(panel, self._sel("setBackgroundColor:"), send(self._cls("NSColor"), self._sel("clearColor")))
        send_bool(panel, self._sel("setHasShadow:"), False)
        send_bool(panel, self._sel("setIgnoresMouseEvents:"), True)
        if hidden_from_screenshots:  # so the next screenshot the model sees doesn't show it (or a caption
            send_long(panel, self._sel("setSharingType:"), SHARING_NONE)  # sits over what she must read)
        send_long(panel, self._sel("setLevel:"), 101)  # pop-up menu level: above normal windows
        # every Space, stationary, over full-screen apps
        send_long(panel, self._sel("setCollectionBehavior:"), (1 << 0) | (1 << 4) | (1 << 8))
        self.view = send(send(self._cls("NSImageView"), self._sel("alloc")), self._sel("init"))
        send_ptr(panel, self._sel("setContentView:"), self.view)
        self.panel = panel
        self.screen_w, self.screen_h = display_size()

    def _send(self, res, *args):
        return ctypes.CFUNCTYPE(res, _vp, _vp, *args)(self._addr)

    def _cls(self, name: str):
        return self._objc.objc_getClass(name.encode())

    def _sel(self, name: str):
        return self._objc.sel_registerName(name.encode())

    def show(self, png: bytes, left: float, top: float, w_pt: float, h_pt: float) -> None:
        """Show `png` (drawn at any scale) as w_pt x h_pt points, its top-left corner at
        (left, top) in screen points counted from the top-left, like screenshots."""
        data = self._send(_vp, ctypes.c_char_p, ctypes.c_ulong)(
            self._cls("NSData"), self._sel("dataWithBytes:length:"), png, len(png))
        blank = self._send(_vp)(self._cls("NSImage"), self._sel("alloc"))
        image = self._send(_vp, _vp)(blank, self._sel("initWithData:"), data)
        self._send(None, CGSize)(image, self._sel("setSize:"), CGSize(w_pt, h_pt))
        self._send(None, _vp)(self.view, self._sel("setImage:"), image)
        bottom = self.screen_h - top - h_pt  # Cocoa counts from the bottom
        self._send(None, CGRect, ctypes.c_bool)(self.panel, self._sel("setFrame:display:"),
                                                CGRect(CGPoint(left, bottom), CGSize(w_pt, h_pt)), True)
        self._send(_vp)(self.panel, self._sel("orderFrontRegardless"))

    def hide(self) -> None:
        self._send(None, _vp)(self.panel, self._sel("orderOut:"), None)

    def pump(self, seconds: float) -> None:
        """Let AppKit draw and handle window events for up to `seconds`."""
        until = self._send(_vp, ctypes.c_double)(self._cls("NSDate"), self._sel("dateWithTimeIntervalSinceNow:"),
                                                 ctypes.c_double(seconds))
        loop = self._send(_vp)(self._cls("NSRunLoop"), self._sel("currentRunLoop"))
        self._send(None, _vp)(loop, self._sel("runUntilDate:"), until)
