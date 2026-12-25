"""System-wide shortcuts through Carbon's RegisterEventHotKey: ⌃Space for his panel, and Esc while he acts.

A hotkey needs no permission (unlike watching every key), and the key press goes to SKIPPER only,
not to the app you are in. The callback runs on the main thread, from the app's event loop.
"""

from __future__ import annotations

import ctypes
import ctypes.util
from typing import Callable

from .settings import carbon_hotkey

_K_EVENT_CLASS_KEYBOARD = int.from_bytes(b"keyb", "big")
_K_EVENT_HOT_KEY_PRESSED = 6
_K_EVENT_PARAM_DIRECT_OBJECT = int.from_bytes(b"----", "big")
_TYPE_EVENT_HOT_KEY_ID = int.from_bytes(b"hkid", "big")
_EVENT_NOT_HANDLED = -9874  # pass the press on to SKIPPER's other shortcut
_SIGNATURE = int.from_bytes(b"FRDY", "big")
PANEL, ESC = 1, 2  # which of SKIPPER's shortcuts
KEY_ESCAPE = 53


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class HotKeyError(RuntimeError):
    pass


class HotKey:  # pragma: no cover - needs a running macOS app
    """One shortcut at a time: `set()` replaces it. `ident` tells SKIPPER's shortcuts apart."""

    def __init__(self, on_press: Callable[[], None], ident: int = PANEL) -> None:
        path = ctypes.util.find_library("Carbon") or "/System/Library/Frameworks/Carbon.framework/Carbon"
        self.carbon = ctypes.CDLL(path)
        c = self.carbon
        c.GetApplicationEventTarget.restype = ctypes.c_void_p
        c.InstallEventHandler.argtypes = [ctypes.c_void_p, _HANDLER, ctypes.c_uint32,
                                          ctypes.POINTER(_EventTypeSpec), ctypes.c_void_p,
                                          ctypes.POINTER(ctypes.c_void_p)]
        c.RegisterEventHotKey.argtypes = [ctypes.c_uint32, ctypes.c_uint32, _EventHotKeyID, ctypes.c_void_p,
                                          ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)]
        c.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        c.GetEventParameter.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
                                        ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
        c.GetEventParameter.restype = ctypes.c_int32
        self.on_press = on_press
        self.ident = ident
        self._ref = ctypes.c_void_p()
        self._handler = _HANDLER(self._fired)  # kept, or ctypes frees it while Carbon still calls it
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOT_KEY_PRESSED)
        handler_ref = ctypes.c_void_p()
        err = c.InstallEventHandler(c.GetApplicationEventTarget(), self._handler, 1, ctypes.byref(spec), None,
                                    ctypes.byref(handler_ref))
        if err:
            raise HotKeyError(f"couldn't listen for shortcuts (error {err})")

    def _fired(self, _call, event, _data) -> int:
        which = _EventHotKeyID()
        err = self.carbon.GetEventParameter(event, _K_EVENT_PARAM_DIRECT_OBJECT, _TYPE_EVENT_HOT_KEY_ID, None,
                                            ctypes.sizeof(which), None, ctypes.byref(which))
        if not err and (which.signature != _SIGNATURE or which.id != self.ident):
            return _EVENT_NOT_HANDLED
        try:
            self.on_press()
        except Exception:
            pass
        return 0

    def set(self, combo: str) -> None:
        code, mods = carbon_hotkey(combo)
        try:
            self.set_code(code, mods)
        except HotKeyError as e:
            raise HotKeyError(f"another app already uses that shortcut ({e}); pick another in Settings") from None

    def set_code(self, code: int, mods: int) -> None:
        self.clear()
        ref = ctypes.c_void_p()
        err = self.carbon.RegisterEventHotKey(code, mods, _EventHotKeyID(_SIGNATURE, self.ident),
                                              self.carbon.GetApplicationEventTarget(), 0, ctypes.byref(ref))
        if err:
            raise HotKeyError(f"error {err}")
        self._ref = ref

    def clear(self) -> None:
        if self._ref:
            self.carbon.UnregisterEventHotKey(self._ref)
            self._ref = ctypes.c_void_p()


class EscKey:
    """Esc as a hotkey, held only while he acts (`watch` to `unwatch`), so Esc twice stops him with no
    Input Monitoring permission (screen/watch.py counts the presses).

    While he holds it, Esc goes to SKIPPER and not to the app in front; his own Esc presses go straight to
    that app (hands.py). Carbon wants the main thread, so `on_main` runs each change there; `watch` and
    `unwatch` can be called from his task's thread. If Esc can't be held, `active` goes False and `problem`
    says why: the watchdog then polls the key instead, where Input Monitoring allows."""

    def __init__(self, make_hotkey: Callable[[Callable[[], None]], object],
                 on_main: Callable[[Callable[[], None]], None]) -> None:
        self._make, self._on_main = make_hotkey, on_main
        self._hotkey = None
        self._press: Callable[[], None] | None = None
        self.active = False
        self.problem = ""

    def watch(self, on_press: Callable[[], None]) -> None:
        self._press = on_press
        self.active = True
        self._on_main(self._sync)

    def unwatch(self) -> None:
        self._press = None
        self.active = False
        self._on_main(self._sync)

    def _fired(self) -> None:
        press = self._press
        if press is not None:
            press()

    def _sync(self) -> None:
        """On the main thread: hold Esc while someone watches it, let it go otherwise. Runs after the calls
        that asked for it, so it acts on the latest one."""
        try:
            if self._hotkey is None:
                self._hotkey = self._make(self._fired)
            if self._press is not None:
                self._hotkey.set_code(KEY_ESCAPE, 0)
                self.problem = ""
            else:
                self._hotkey.clear()
        except Exception as e:  # another app holds Esc, or Carbon refused
            self.active = False
            self.problem = str(e) or type(e).__name__
