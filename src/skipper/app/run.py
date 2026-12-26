"""`skipper app`: start the panel, the menu bar icon and the shortcut, then run until you quit."""

from __future__ import annotations

import fcntl
import platform
import signal
import time

from ..config import Config
from ..console import Console

_KEEP: list = []  # the app's objects live as long as the app: nothing may be garbage collected
SHOW_NOTICE = "local.skipper.assistant.show"  # a second `skipper app` asks the running one to show its panel


def _only_one(cfg: Config):
    """Hold a lock for as long as this app runs. None when another SKIPPER already holds it."""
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
        out.error("The panel is macOS only for now. Use `skipper` (voice) or `skipper chat` instead.")
        return 2
    try:
        from AppKit import NSApplication
        from Foundation import NSDistributedNotificationCenter, NSObject
        from PyObjCTools import AppHelper, MachSignals
    except ImportError:
        out.error("The panel needs PyObjC: pip install pyobjc-framework-Cocoa")
        return 2
    from .. import __version__
    from ..bridge import BridgeServer, socket_path
    from . import bundle, checkup, permissions
    from .controller import Controller
    from ..screen import watch as screen_watch
    from .hotkey import ESC, EscKey, HotKey, HotKeyError
    from .settings import save, shortcut_label
    from .ui import PanelUI

    if bundle.in_app():
        bundle.apply_launch_conf()  # the PATH your terminal had at install, even with an older launcher
    lock = _only_one(cfg)
    if lock is None:
        NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
            SHOW_NOTICE, None, None, True)
        out.info(f"{cfg.name} is already running: I've opened his panel.")
        return 0

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # accessory: a menu bar icon, no Dock icon
    if not bundle.in_app() and (bundle.ICONS / "icon.png").exists():  # SKIPPER.app has its own
        from AppKit import NSImage

        app.setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(str(bundle.ICONS / "icon.png")))
    log_file = (cfg.home / "app.log").open("a", encoding="utf-8")

    def log(line: str) -> None:
        log_file.write(f"{time.strftime('%H:%M:%S')} {line}\n")
        log_file.flush()

    ui = PanelUI.alloc().init()
    controller = Controller(cfg, ui, save=lambda updates: save(cfg.home / ".env", updates), log=log)
    ui.controller = controller
    ui.set_text_size(cfg.text_size)  # Settings > Text size (Q16)
    setup_events = []  # the welcome window's step checks (Q9), once it exists

    def shortcut_pressed() -> None:
        for mark in setup_events:
            mark("shortcut")
        ui.toggle_panel()

    hotkey = HotKey(shortcut_pressed)

    def set_shortcut(combo: str) -> str | None:
        try:
            hotkey.set(combo)
        except (HotKeyError, ValueError) as e:
            return str(e)
        ui.open_item.setTitle_(f"Open SKIPPER  ({shortcut_label(combo)})")
        return None

    ui.on_shortcut_change = set_shortcut
    shortcut = cfg.shortcut
    problem = set_shortcut(shortcut)
    if problem and shortcut != "ctrl+alt+space":
        out.warn(f"{shortcut_label(shortcut)}: {problem}. Using ⌃⌥Space instead.")
        shortcut = "ctrl+alt+space"
        problem = set_shortcut(shortcut)
    ui.shortcut = shortcut

    # Esc twice stops him: Esc is a hotkey he holds only while he acts, so it needs no Input Monitoring
    esc_key = EscKey(lambda fired: HotKey(fired, ident=ESC), on_main=AppHelper.callAfter)
    screen_watch.use_esc_hotkey(esc_key)
    screen_watch.when_esc(controller.esc_while_asking)  # one Esc while he asks you something: No

    # Claude Code (through `skipper mcp`) hands his tasks here; refused unless the bridge is on in settings
    bridge = BridgeServer(socket_path(cfg.home), controller.bridge, log=log)
    bridge_problem = bridge.start()
    if bridge_problem:
        log(f"bridge: {bridge_problem}")

    # menu bar icon > Permissions…: a page of System Settings at a time, with what to do there (permission_window.py)
    perm_window = []  # built the first time, and again if you've changed how he uses your Mac

    def make_checkup():  # what changed since SKIPPER last checked: macOS turning a switch off, a new launcher
        return checkup.Checkup(cfg.home, controller.cfg.control, in_app=bundle.in_app(),
                               launcher=checkup.launcher_id(bundle.installed_app()), version=permissions.macos_version(),
                               app_version=__version__, managed=managed, host=permissions.owner())

    managed = checkup.is_managed()

    def restart():
        import os
        import subprocess

        subprocess.Popen(permissions.relaunch_command(str(bundle.installed_app()), os.getppid()), start_new_session=True)
        quit_now()

    def show_permissions():
        if not perm_window or perm_window[0].setup.control != controller.cfg.control:
            from .permission_window import PermissionWindow

            w = PermissionWindow.alloc().initWithSetup_(
                permissions.Setup(controller.cfg.control, who=permissions.owner()))
            w.checkup = make_checkup()
            if bundle.in_app():
                w.bundle_id, w.on_restart = bundle.BUNDLE_ID, restart
            w.refresh()
            perm_window[:] = [w]
        perm_window[0].show()

    ui.on_permissions = show_permissions
    controller.mic_access = permissions.mic_access
    controller.on_mic_blocked = lambda: permissions.open_url(permissions.BY_KEY["microphone"].url)

    # menu bar icon > Brains… (Q8), Welcome… (Q9), Check for Updates… (Q10)
    from ..memory import Memory
    from .setup_windows import BrainsWindow, MemoryWindow, WelcomeWindow

    memory_window = MemoryWindow.alloc().initWithMemory_(Memory(cfg.home))
    ui.on_memory = memory_window.show  # menu bar icon > Memory… (#12)

    brains_window = BrainsWindow.alloc().initWithUse_(lambda key: controller.update("model", key))

    def permissions_on(name: str):
        def check() -> bool:
            try:
                from ..screen import macos

                return bool(macos.can_record_screen()) if name == "screen" else False
            except Exception:  # not a Mac with Quartz: the step stays until you pass it
                return False
        return check
    ui.on_brains = brains_window.show

    def first_task() -> None:
        ui.show()
        controller.guided("Where is dark mode in System Settings? Point to it.")

    welcome = WelcomeWindow.alloc().initWithHome_actions_(cfg.home, {
        "welcome": lambda: (ui.show(), controller.submit("what will you never do?")),
        "brain": brains_window.show, "screen": show_permissions, "task": first_task,
        "voice": lambda: (ui.show(), controller.listen()), "shortcut": ui.show})
    setup_events.append(lambda key: AppHelper.callAfter(lambda: welcome.mark(key)))
    brains_window.on_ready = lambda: welcome.mark("brain")  # a brain is signed in
    welcome.checks = {"screen": permissions_on("screen")}
    controller.on_event = setup_events[0]
    ui.on_welcome = welcome.show

    def check_for_updates() -> None:
        from .updates import check_for_updates as run_check

        run_check(ui, log, in_app=bundle.in_app(), reinstall=lambda: bundle.install_app(cfg.home),
                  quit_now=lambda: quit_now(), app=bundle.installed_app())

    ui.on_updates = check_for_updates

    # The pill under the notch while the panel is hidden, his menu bar mark and his sounds (Q13, Q18)
    from .pill import Pill

    ui.pill = Pill.alloc().initWithActions_({"Stop": controller.stop, "Continue": controller.carry_on,
                                             "Show me": ui.show})

    # Routines (#25): checked twice a minute; one runs when he's free, asking first if you said so
    from datetime import datetime

    from Foundation import NSTimer

    from ..routines import Routines
    from .clock import RoutineClock

    routines = Routines(cfg.home)

    def ask_first(routine, run_it, not_now) -> None:
        ui.pill.show(f"{routine.at} \u00b7 {routine.request[:48]}", ("Run", "Not now"),
                     once={"Run": run_it, "Not now": not_now})

    routine_clock = RoutineClock(routines, busy=lambda: controller.busy, ask=ask_first,
                                 run=controller.run_routine,
                                 log=log, now=datetime.now)
    clock_timer = NSTimer.timerWithTimeInterval_repeats_block_(30.0, True, lambda t: routine_clock.tick())
    from Foundation import NSRunLoop, NSRunLoopCommonModes

    NSRunLoop.mainRunLoop().addTimer_forMode_(clock_timer, NSRunLoopCommonModes)

    from AppKit import NSWorkspace, NSWorkspaceDidLaunchApplicationNotification
    from Foundation import NSOperationQueue

    def app_launched(note) -> None:  # "when Zoom opens …" routines
        launched = note.userInfo().get("NSWorkspaceApplicationKey") if note.userInfo() else None
        if launched is not None and launched.localizedName():
            routine_clock.app_opened(str(launched.localizedName()))

    ui.launch_observer = NSWorkspace.sharedWorkspace().notificationCenter().addObserverForName_object_queue_usingBlock_(
        NSWorkspaceDidLaunchApplicationNotification, None, NSOperationQueue.mainQueue(), app_launched)

    def control_changed(control: str) -> None:  # asked for the first time he's allowed to act, not before
        if permissions.missing(control):
            show_permissions()

    controller.on_control = control_changed
    if bundle.in_app():
        ui.enable_login_item(bundle.login_enabled, bundle.set_login)

    # A second launch (Spotlight, Launchpad or `skipper app`) shows this panel instead of starting another.
    class SkipperShowObserver(NSObject):
        def fire_(self, notification):
            ui.show()

    observer = SkipperShowObserver.alloc().init()
    NSDistributedNotificationCenter.defaultCenter().addObserver_selector_name_object_(
        observer, "fire:", SHOW_NOTICE, None)

    # Ctrl+C in the terminal, or macOS asking us to quit: stop him, then quit.
    def quit_now(*_):
        controller.stop()
        if controller._wake is not None:
            controller._wake.close()
        bridge.close()
        app.terminate_(None)

    MachSignals.signal(signal.SIGINT, quit_now)
    MachSignals.signal(signal.SIGTERM, quit_now)

    _KEEP.extend([app, ui, controller, hotkey, esc_key, log_file, lock, observer, bridge])
    controller.warm_up()
    controller.listen_for_name()  # Settings > Listen for the wake word

    key = shortcut_label(shortcut) if not problem else "the menu bar icon"
    where = "" if bundle.in_app() else " Ctrl+C here quits."
    out.info(f"{cfg.name} is running, control: {cfg.control}. Open him with {key} or his icon in the menu "
             f"bar.{where}")
    log(f"started: control {cfg.control}, shortcut {shortcut}, model {cfg.model}, bridge {cfg.bridge}, "
        f"{'SKIPPER.app' if bundle.in_app() else 'from a terminal'}")
    ui.her(f"Hi {cfg.title}. Type or press the microphone. {key} opens me from any app.")
    missing_note = permissions.note(cfg.control)
    if missing_note:
        ui.note(missing_note)
        log(missing_note)
    doctor = make_checkup()  # after an update, a restart or a rebuilt app: what changed, and the fix
    found = doctor.run()
    doctor.remember()
    for f in found:
        log(f"check-up: {f.text}")
    if found:
        ui.note(found[0].text)
    ui.show()
    if welcome.first.needed:  # the first run (Q9): it opens the coach itself at its Screen Recording step
        welcome.show()
    elif missing_note or any(f.fix in {"reset", "turn on"} for f in found):
        show_permissions()  # he can't work without them: open the walk-through (it picks up after a restart too)
    AppHelper.runEventLoop()
    return 0
