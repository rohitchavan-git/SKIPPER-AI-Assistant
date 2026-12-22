"""A system-wide shortcut (⌃Space) through Carbon's RegisterEventHotKey.

It needs no permission (unlike watching every key), and the key press goes to FRIDAY only,
not to the app you are in. The callback runs on the main thread, from the app's event loop.
"""

from __future__ import annotations

import ctypes
import ctypes.util
from typing import Callable

from .settings import carbon_hotkey

_K_EVENT_CLASS_KEYBOARD = int.from_bytes(b"keyb", "big")
_K_EVENT_HOT_KEY_PRESSED = 6
_SIGNATURE = int.from_bytes(b"FRDY", "big")


class _EventTypeSpec(ctypes.Structure):
    _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]


class _EventHotKeyID(ctypes.Structure):
    _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]


_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)


class HotKeyError(RuntimeError):
    pass


class HotKey:  # pragma: no cover - needs a running macOS app
    """One shortcut at a time: `set()` replaces it."""

    def __init__(self, on_press: Callable[[], None]) -> None:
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
        self.on_press = on_press
        self._ref = ctypes.c_void_p()
        self._handler = _HANDLER(self._fired)  # kept, or ctypes frees it while Carbon still calls it
        spec = _EventTypeSpec(_K_EVENT_CLASS_KEYBOARD, _K_EVENT_HOT_KEY_PRESSED)
        handler_ref = ctypes.c_void_p()
        err = c.InstallEventHandler(c.GetApplicationEventTarget(), self._handler, 1, ctypes.byref(spec), None,
                                    ctypes.byref(handler_ref))
        if err:
            raise HotKeyError(f"couldn't listen for shortcuts (error {err})")

    def _fired(self, _call, _event, _data) -> int:
        try:
            self.on_press()
        except Exception:
            pass
        return 0

    def set(self, combo: str) -> None:
        code, mods = carbon_hotkey(combo)
        self.clear()
        ref = ctypes.c_void_p()
        err = self.carbon.RegisterEventHotKey(code, mods, _EventHotKeyID(_SIGNATURE, 1),
                                              self.carbon.GetApplicationEventTarget(), 0, ctypes.byref(ref))
        if err:
            raise HotKeyError(f"another app already uses that shortcut (error {err}); pick another in Settings")
        self._ref = ref

    def clear(self) -> None:
        if self._ref:
            self.carbon.UnregisterEventHotKey(self._ref)
            self._ref = ctypes.c_void_p()
