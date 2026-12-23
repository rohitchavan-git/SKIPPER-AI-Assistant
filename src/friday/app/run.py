"""`friday app`: start the panel, the menu bar icon and the shortcut, then run until you quit."""

from __future__ import annotations

import fcntl
import platform
import signal
import time

from ..config import Config
from ..console import Console

_KEEP: list = []  # the app's objects live as long as the app: nothing may be garbage collected
SHOW_NOTICE = "local.friday.assistant.show"  # a second `friday app` asks the running one to show its panel


def _only_one(cfg: Config):
    """Hold a lock for as long as this app runs. None when another FRIDAY already holds it."""
    cfg.home.mkdir(parents=True, exist_ok=True)
    f = (cfg.home / "app.lock").open("w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def run_app(cfg: Config, out: Console) -> int:  # pragma: no cover - needs a Mac screen
    if platform.system() != "Darwin":
        out.error("The panel is macOS only for now. Use `friday` (voice) or `friday chat` instead.")
        return 2
    try:
        from AppKit import NSApplication
        from Foundation import NSDistributedNotificationCenter, NSObject
        from PyObjCTools import AppHelper, MachSignals
    except ImportError:
        out.error("The panel needs PyObjC: pip install pyobjc-framework-Cocoa")
        return 2
    from ..bridge import BridgeServer, socket_path
    from . import bundle, permissions
    from .controller import Controller
    from .hotkey import HotKey, HotKeyError
    from .settings import save, shortcut_label
    from .ui import PanelUI

    lock = _only_one(cfg)
    if lock is None:
        NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
            SHOW_NOTICE, None, None, True)
        out.info(f"{cfg.name} is already running: I've opened her panel.")
        return 0

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # accessory: a menu bar icon, no Dock icon
    log_file = (cfg.home / "app.log").open("a", encoding="utf-8")

    def log(line: str) -> None:
        log_file.write(f"{time.strftime('%H:%M:%S')} {line}\n")
        log_file.flush()

    ui = PanelUI.alloc().init()
    controller = Controller(cfg, ui, save=lambda updates: save(cfg.home / ".env", updates), log=log)
    ui.controller = controller
    hotkey = HotKey(ui.toggle_panel)

    def set_shortcut(combo: str) -> str | None:
        try:
            hotkey.set(combo)
        except (HotKeyError, ValueError) as e:
            return str(e)
        ui.open_item.setTitle_(f"Open FRIDAY  ({shortcut_label(combo)})")
        return None

    ui.on_shortcut_change = set_shortcut
    shortcut = cfg.shortcut
    problem = set_shortcut(shortcut)
    if problem and shortcut != "ctrl+alt+space":
        out.warn(f"{shortcut_label(shortcut)}: {problem}. Using ⌃⌥Space instead.")
        shortcut = "ctrl+alt+space"
        problem = set_shortcut(shortcut)
    ui.shortcut = shortcut

    # Claude Code (through `friday mcp`) hands her tasks here; refused unless the bridge is on in settings
    bridge = BridgeServer(socket_path(cfg.home), controller.bridge, log=log)
    bridge_problem = bridge.start()
    if bridge_problem:
        log(f"bridge: {bridge_problem}")

    ui.on_permissions = lambda: permissions.request(permissions.missing(cfg.control) or ["Accessibility"])
    if bundle.in_app():
        ui.enable_login_item(bundle.login_enabled, bundle.set_login)

    # A second launch (Spotlight, Launchpad or `friday app`) shows this panel instead of starting another.
    class FridayShowObserver(NSObject):
        def fire_(self, notification):
            ui.show()

    observer = FridayShowObserver.alloc().init()
    NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        observer, "fire:", SHOW_NOTICE, None)

    # Ctrl+C in the terminal, or macOS asking us to quit: stop her, then quit.
    def quit_now(*_):
        controller.stop()
        bridge.close()
        app.terminate_(None)

    MachSignals.signal(signal.SIGINT, quit_now)
    MachSignals.signal(signal.SIGTERM, quit_now)

    _KEEP.extend([app, ui, controller, hotkey, log_file, lock, observer, bridge])
    controller.warm_up()

    key = shortcut_label(shortcut) if not problem else "the menu bar icon"
    where = "" if bundle.in_app() else " Ctrl+C here quits."
    out.info(f"{cfg.name} is running, control: {cfg.control}. Open her with {key} or the ✨ icon in the menu "
             f"bar.{where}")
    log(f"started: control {cfg.control}, shortcut {shortcut}, model {cfg.model}, bridge {cfg.bridge}, "
        f"{'FRIDAY.app' if bundle.in_app() else 'from a terminal'}")
    ui.her(f"Hi {cfg.title}. Type or press the microphone. {key} opens me from any app.")
    missing_note = permissions.note(cfg.control)
    if missing_note:
        ui.note(missing_note)
        log(missing_note)
    ui.show()
    AppHelper.runEventLoop()
    return 0
