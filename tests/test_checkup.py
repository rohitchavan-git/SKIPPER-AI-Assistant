"""The permissions check-up: what changed since SKIPPER last checked, and the smallest fix."""

import json

from skipper.app import checkup
from skipper.app.checkup import Checkup


def doctor(tmp_path, on=(), launcher="app-1", in_app=True, version=(27, 2), app_version="0.15.0", **kw):
    return Checkup(tmp_path, "full", in_app=in_app, launcher=launcher, version=version, app_version=app_version,
                   check=lambda key: key in on, **kw)


def test_nothing_to_say_the_first_time_or_when_all_still_works(tmp_path):
    assert doctor(tmp_path).run() == []
    d = doctor(tmp_path, on={"screen", "accessibility"})
    d.remember()
    assert d.run() == [] and "nothing has changed" in d.summary()
    saved = json.loads((tmp_path / "permissions.json").read_text())
    assert saved["granted"] == {"screen": "app-1", "accessibility": "app-1"} and saved["version"] == "0.15.0"


def test_a_switch_macos_turned_off_is_named_with_the_likely_reason(tmp_path):
    doctor(tmp_path, on={"screen", "accessibility"}).remember()
    found = doctor(tmp_path, on={"accessibility"}).run()
    assert [(f.key, f.fix) for f in found] == [("screen", "turn on")]
    assert "macOS turned off Screen Recording" in found[0].text and "every so often" in found[0].text
    found = doctor(tmp_path, on={"screen"}, version=(27, 3)).run()
    assert "System & App Protection Override" in found[0].text and "after a restart" in found[0].text


def test_a_rebuilt_app_gets_a_reset_where_macos_allows_one(tmp_path):
    doctor(tmp_path, on={"screen", "accessibility"}).remember()
    found = doctor(tmp_path, launcher="app-2").run()
    assert [(f.key, f.fix) for f in found] == [("screen", "reset"), ("accessibility", "reset")]
    assert "counts it as a new app" in found[0].text
    found = doctor(tmp_path, launcher="app-2", version=(27, 3)).run()
    assert found[1].fix == "turn on" and "remove SKIPPER with −" in found[1].text  # no reset on 27.3 yet


def test_a_switch_works_again_once_turned_back_on(tmp_path):
    doctor(tmp_path, on={"screen"}).remember()
    d = doctor(tmp_path, on={"screen"}, launcher="app-2")
    assert d.run() == []  # it works for the new app too
    d.remember()
    assert json.loads((tmp_path / "permissions.json").read_text())["granted"]["screen"] == "app-2"


def test_from_a_terminal_it_remembers_nothing_and_points_to_the_app(tmp_path):
    d = doctor(tmp_path, on={"screen"}, in_app=False, host="Terminal")
    d.remember()
    assert not (tmp_path / "permissions.json").exists()  # those were Terminal's permissions
    found = d.run()
    assert found[0].fix == "open app" and "running from Terminal" in found[0].text
    assert doctor(tmp_path, in_app=False, launcher="").run() == []  # no SKIPPER.app to open


def test_after_an_update_she_says_everything_still_works(tmp_path):
    doctor(tmp_path, on={"screen", "accessibility"}, app_version="0.14.0").remember()
    found = doctor(tmp_path, on={"screen", "accessibility"}).run()
    assert [f.text for f in found] == ["Updated to 0.15.0: every permission SKIPPER had still works."]


class Out:
    def __init__(self, text):
        self.stdout = text


def test_a_managed_mac_is_named(tmp_path):
    found = doctor(tmp_path, managed=True).run()
    assert "organisation manages this Mac" in found[0].text
    assert checkup.is_managed(lambda *a, **kw: Out("Enrolled via DEP: No\nMDM enrollment: Yes"))
    assert not checkup.is_managed(lambda *a, **kw: Out("Enrolled via DEP: No\nMDM enrollment: No"))


def test_launcher_id_follows_the_launchers_bytes(tmp_path):
    app = tmp_path / "SKIPPER.app"
    assert checkup.launcher_id(app) == ""
    exe = app / "Contents" / "MacOS" / "SKIPPER"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"one")
    first = checkup.launcher_id(app)
    exe.write_bytes(b"two")
    assert first and checkup.launcher_id(app) != first
