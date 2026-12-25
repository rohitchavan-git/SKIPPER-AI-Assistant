"""Any installed app, by the name you use for it, in any language."""

import pytest

from skipper import apps
from skipper.actions import parse

HERE = ["Google Chrome", "Visual Studio Code", "WhatsApp", "Notes", "System Settings", "Calculator", "Calendar",
        "TextEdit", "Safari", "Microsoft Word", "INDmoney", "zoom.us"]


@pytest.mark.parametrize("said,app", [
    ("chrome", "Google Chrome"), ("vs code", "Visual Studio Code"), ("NOTES", "Notes"), ("text edit", "TextEdit"),
    ("व्हॉट्सॲप", "WhatsApp"), ("व्हाट्सएप", "WhatsApp"), ("सेटिंग्ज", "System Settings"), ("कैलकुलेटर", "Calculator"),
    ("word", "Microsoft Word"), ("indmoney", "INDmoney"), ("safar", "Safari"), ("calculater", "Calculator"),
    ("zoom", "zoom.us"), ("whats app", "WhatsApp"),
])
def test_names_people_use_find_the_installed_app(said, app):
    assert apps.resolve(said, HERE) == app


def test_unknown_or_ambiguous_names_find_nothing_but_suggest(tmp_path):
    assert apps.resolve("photoshop", HERE) is None and apps.resolve("cal", HERE) is None  # Calculator or Calendar?
    assert apps.suggest("calclator", HERE)[0] == "Calculator"


def test_the_list_comes_from_the_applications_folders(tmp_path):
    (tmp_path / "Notes.app").mkdir()
    (tmp_path / "Setapp").mkdir()
    (tmp_path / "Setapp" / "CleanShot X.app").mkdir()
    (tmp_path / "readme.txt").write_text("")
    assert apps.installed([tmp_path, tmp_path / "missing"]) == ["CleanShot X", "Notes"]


def test_hindi_and_marathi_app_names_pass_the_gate():
    assert parse(">> open_app व्हॉट्सॲप").arg == "व्हॉट्सॲप" and parse(">> open_app कॅल्क्युलेटर").verb == "open_app"
