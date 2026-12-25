"""Permissions… (his menu bar icon's menu) walks you through macOS's permissions one System Settings page at a time.
Nothing here touches real permissions: the checks, prompts and System Settings are stand-ins."""

import sys

import pytest

from skipper.app import permissions
from skipper.app.permissions import BY_KEY, Setup


class Mac:
    """Which switches are on, the prompts asked for, and the pages opened."""

    def __init__(self, on=(), prompts=()):
        self.on, self.prompts = set(on), set(prompts)
        self.asked, self.opened = [], []

    def check(self, key):
        return key in self.on

    def ask(self, key):
        self.asked.append(key)
        return key in self.prompts

    def open(self, url):
        self.opened.append(url)


def setup(control="full", mac=None, version=(26, 0)):
    mac = mac or Mac()
    return Setup(control, who="SKIPPER", check=mac.check, asker=mac.ask, opener=mac.open, version=version), mac


def page(name):
    return f"x-apple.systempreferences:com.apple.preference.security?Privacy_{name}"


def test_each_permission_opens_its_own_page_in_system_settings():
    assert [p.url for p in permissions.PERMISSIONS] == [
        page("ScreenCapture"), page("Accessibility"), page("ListenEvent"), page("Microphone")]
    assert permissions.FULL_DISK_URL == page("AllFiles")
    assert "Full Disk Access" not in {p.name for p in permissions.PERMISSIONS}  # he doesn't need it


def test_what_each_control_level_needs():
    s, _ = setup("full")
    assert [p.key for p in s.missing()] == ["screen", "accessibility"]
    assert s.state(BY_KEY["microphone"]) == "optional"  # typing works without it
    assert s.state(BY_KEY["input"]) == "optional"  # Esc twice is a hotkey while he acts: no permission
    s, _ = setup("guide")
    assert [p.key for p in s.missing()] == ["screen"]
    assert s.state(BY_KEY["accessibility"]) == "not needed"
    s, _ = setup("off")
    assert s.missing() == [] and s.all_set()


def test_set_up_opens_each_page_in_turn_as_soon_as_its_switch_is_on():
    s, mac = setup()
    assert "Click Set up" in s.instruction()
    s.start()
    assert mac.asked == ["screen"] and mac.opened == [page("ScreenCapture")]  # listed there, then opened
    assert s.instruction() == ("In System Settings > Screen Recording: Turn on SKIPPER. When macOS offers "
                               "Quit & Reopen, choose it.")
    assert not s.tick()  # nothing changed yet: no new page
    mac.on.add("screen")
    assert s.tick() and s.current is BY_KEY["accessibility"] and mac.opened[-1] == page("Accessibility")
    mac.on.add("accessibility")
    assert s.tick() and s.current is None and s.all_set()  # Input Monitoring isn't asked for
    assert s.instruction().startswith("All set.")
    assert len(mac.opened) == 2  # and nothing opened twice


def test_switches_macos_applies_after_a_restart_are_not_asked_again_and_the_window_offers_a_restart():
    s, mac = setup()
    s.start()  # Screen Recording: switched on, but it only counts once SKIPPER restarts
    s.next()
    assert s.state(BY_KEY["screen"]) == "restart" and s.current is BY_KEY["accessibility"]
    mac.on.add("accessibility")
    s.tick()
    assert s.current is None and s.restart_needed()
    assert mac.opened.count(page("ScreenCapture")) == 1
    assert s.instruction().startswith("Restart SKIPPER to finish")


def test_macos_version_is_read_as_major_and_minor():
    assert permissions.macos_version("27.2.1") == (27, 2)
    assert permissions.macos_version("26") == (26, 0)
    assert permissions.macos_version("") == (0, 0)


def test_the_clicking_switch_is_named_as_each_macos_names_it():
    assert permissions.control_permission((26, 4)) is BY_KEY["accessibility"]
    renamed = permissions.control_permission((27, 2))
    assert renamed.name == "Device Control and Data Access" and renamed.url == page("Accessibility")
    moved = permissions.control_permission((27, 3))
    assert moved.name == "System & App Protection Override"
    assert moved.url == "x-apple.systempreferences:com.apple.preference.security"  # not the new Accessibility
    assert "Override System Protections" in moved.how and moved.needed("full") and not moved.needed("guide")
    assert [p.name for p in permissions.permissions_for((27, 3))] == [
        "Screen Recording", "System & App Protection Override", "Input Monitoring", "Microphone"]


def test_on_macos_27_the_setup_says_what_that_mac_shows():
    s, mac = setup(version=(27, 1))
    mac.on.add("screen")
    s.tick()
    s.start()
    assert s.instruction().startswith("In System Settings > Device Control and Data Access: Turn on SKIPPER.")
    assert s.can_reset
    s, mac = setup(version=(27, 3))
    mac.on.add("screen")
    s.tick()
    s.start()
    assert "System & App Protection Override" in s.instruction() and "click +" in s.instruction()
    assert mac.opened == ["x-apple.systempreferences:com.apple.preference.security"]
    assert not s.can_reset  # its reset name on 27.3 isn't known yet


def test_a_prompt_of_macos_own_needs_no_page():
    s, mac = setup(mac=Mac(prompts={"microphone"}))
    s.start(BY_KEY["microphone"])
    assert mac.asked == ["microphone"] and mac.opened == []


def test_the_start_note_names_everything_missing():
    text = permissions.note("full", who="SKIPPER", need=["Screen Recording", "Accessibility", "Input Monitoring"])
    assert "SKIPPER needs Screen Recording, Accessibility and Input Monitoring permission" in text
    assert "Permissions…" in text


def test_restart_waits_for_the_old_app_to_go_and_reset_names_only_skipper():
    cmd = permissions.relaunch_command("/Users/me/My Apps/SKIPPER.app", 4321)
    assert cmd[:2] == ["/bin/sh", "-c"]
    assert "while kill -0 4321" in cmd[2] and "open '/Users/me/My Apps/SKIPPER.app'" in cmd[2]
    assert permissions.reset_accessibility_command("local.skipper.assistant") == [
        "tccutil", "reset", "Accessibility", "local.skipper.assistant"]  # never every app's entry


# ---- the window ------------------------------------------------------------------------------------

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="draws with AppKit")


def window(s, bundle_id=None):
    from AppKit import NSApplication

    NSApplication.sharedApplication()
    from skipper.app.permission_window import PermissionWindow

    w = PermissionWindow.alloc().initWithSetup_(s)
    w.bundle_id = bundle_id
    w.refresh()
    return w


def states(w):
    return {p.key: state.stringValue() for p, _, state, _ in w.rows}


@mac_only
def test_the_window_shows_each_permission_and_walks_you_through():
    s, mac = setup(mac=Mac(on={"microphone"}))
    w = window(s)
    assert states(w) == {"screen": "Needed", "accessibility": "Needed", "input": "Optional", "microphone": "On"}
    assert not w.setup_button.isHidden() and w.next_button.isHidden()
    assert w.reset_button.isHidden()  # only SKIPPER.app's own entry can be reset
    w.setUp_(None)
    assert mac.opened == [page("ScreenCapture")]
    assert states(w)["screen"] == "Page open" and not w.next_button.isHidden()
    assert w.setup_button.isHidden()  # Next step takes its place
    assert "Screen Recording" in w.instruction.stringValue()
    w.turnOn_(w.rows[2][3])  # its own button: Input Monitoring, optional, can still be turned on
    assert mac.opened[-1] == page("ListenEvent")
    assert w.window.frame().size.height < 600  # fits a small screen


@mac_only
def test_the_window_names_the_switch_as_this_mac_does():
    s, _ = setup(version=(27, 2))
    w = window(s, bundle_id="local.skipper.assistant")
    assert [p.name for p, *_ in w.rows][1] == "Device Control and Data Access"
    assert not w.reset_button.isHidden() and w.reset_button.title() == "Reset…"
    s, _ = setup(version=(27, 3))
    w = window(s, bundle_id="local.skipper.assistant")
    assert [p.name for p, *_ in w.rows][1] == "System & App Protection Override"
    assert w.reset_button.isHidden()


@mac_only
def test_resetting_a_stale_accessibility_entry_asks_first_then_opens_the_page():
    s, mac = setup()
    w = window(s, bundle_id="local.skipper.assistant")
    assert not w.reset_button.isHidden()
    reset = []
    w.resetter = lambda key, bundle_id, version: reset.append((key, bundle_id)) or True
    w.confirm = lambda *a: False
    w.resetSwitch_(None)
    assert reset == [] and mac.opened == []  # you said Cancel
    w.confirm = lambda *a: True
    w.resetSwitch_(None)
    assert reset == [("accessibility", "local.skipper.assistant")]
    assert mac.asked == ["accessibility"] and mac.opened == [page("Accessibility")]


@mac_only
def test_full_disk_access_only_opens_its_page():
    s, mac = setup()
    w = window(s)
    w.openFullDisk_(None)
    assert mac.opened == [page("AllFiles")] and mac.asked == []


def test_reset_names_one_switch_of_skipper_only():
    assert permissions.reset_command("screen", "local.skipper.assistant", (27, 2)) == [
        "tccutil", "reset", "ScreenCapture", "local.skipper.assistant"]
    assert permissions.reset_command("accessibility", "b", (27, 2))[2] == "Accessibility"
    assert permissions.reset_command("accessibility", "b", (27, 3)) is None  # its 27.3 name isn't known yet
    assert permissions.reset_command("nonsense", "b", (26, 0)) is None


def test_the_window_goes_beside_system_settings_where_there_is_room():
    screen = (0, 25, 1440, 875)  # x, y, w, h from the top left, under the menu bar
    assert permissions.beside((100, 100, 700, 600), screen, (600, 500)) == (812, 100)  # to its right
    assert permissions.beside((700, 100, 700, 600), screen, (600, 500)) == (88, 100)  # to its left
    assert permissions.beside((300, 100, 900, 600), screen, (600, 500)) == (828, 100)  # over the screen's edge
    assert permissions.beside((100, 600, 700, 600), screen, (600, 500))[1] == 400  # kept on screen


@mac_only
def test_the_window_shows_the_check_up_and_resets_the_switch_that_went_stale(tmp_path):
    from skipper.app.checkup import Checkup

    s, mac = setup(mac=Mac(on={"accessibility"}))
    w = window(s, bundle_id="local.skipper.assistant")
    assert w.checkup_label.isHidden()  # no check-up given
    (tmp_path / "permissions.json").write_text('{"granted": {"screen": "old-app"}, "version": "0.15.0"}')
    w.checkup = Checkup(tmp_path, "full", in_app=True, launcher="new-app", version=(26, 0), app_version="0.15.0",
                        check=mac.check)
    w.refresh()
    assert "SKIPPER.app changed since you turned on Screen Recording" in w.checkup_label.stringValue()
    assert w.reset_key == "screen" and w.reset_button.title() == "Reset Screen Recording…"


@mac_only
def test_the_window_moves_beside_system_settings_once_a_page_is_open():
    s, mac = setup()
    w = window(s)
    w.find_settings = lambda: None
    assert not w.dock()  # no page open
    w.setUp_(None)
    assert not w.dock()  # System Settings not there yet
    w.find_settings = lambda: (100, 100, 400, 500)
    assert w.dock()
    assert not w.dock()  # once a page: you can move it
