"""#5: the basics without the model. Brightness, Do Not Disturb, screenshots and finding files, matched in
English, Hindi, Marathi and Hinglish (volume too), run in milliseconds, said in your reply language, and taken
back where they can be. Do Not Disturb has no macOS command: your shortcut if you have one, else the screen."""

import subprocess
import time
from pathlib import Path

import pytest

from skipper import actions as actions_module
from skipper import basics, instant
from skipper.actions import ActionRefused, parse

from test_journal import assistant, make_actions

# ---- what he hears ---------------------------------------------------------------------------------


@pytest.mark.parametrize("said,command", [
    ("brightness up", "brightness up"), ("set brightness to 70", "brightness 70"), ("dim the screen", "brightness down"),
    ("make the screen brighter", "brightness up"), ("brightness badhao", "brightness up"),
    ("screen ki brightness kam karo", "brightness down"), ("ब्राइटनेस कम करो", "brightness down"),
    ("ब्राइटनेस वाढव", "brightness up"), ("awaaz kam karo", "volume down"), ("आवाज़ बढ़ाओ", "volume up"),
    ("आवाज वाढव", "volume up"), ("आवाज बंद करो", "volume mute"), ("mute karo", "volume mute"),
    ("turn on do not disturb", "focus on"), ("dnd off", "focus off"), ("disable focus mode", "focus off"),
    ("do not disturb chalu karo", "focus on"), ("डू नॉट डिस्टर्ब बंद करो", "focus off"), ("silence notifications", "focus on"),
    ("take a screenshot", "screenshot screen"), ("take a screenshot of this window", "screenshot window"),
    ("screenshot of part of the screen", "screenshot selection"), ("screenshot lo", "screenshot screen"),
    ("स्क्रीनशॉट घे", "screenshot screen"), ("find my budget file", "findfile budget"),
    ("where is the tax pdf", "findfile tax pdf"), ("search my files for invoice 2041", "findfile invoice 2041"),
    ("meri resume file dhundo", "findfile resume"), ("माझी पासपोर्ट फाइल शोध", "findfile पासपोर्ट"),
    ("Rohit, please find my rent agreement document", "findfile rent agreement"),
])
def test_the_basics_are_heard_in_four_languages(said, command):
    quick = instant.match(said)
    assert quick is not None and quick.actions == [command]


@pytest.mark.parametrize("said", ["find the cheapest flight", "find my keys and call mom", "brightness of the moon",
                                  "take a screenshot and mail it to Asha", "dnd"])
def test_anything_more_goes_to_the_model(said):
    quick = instant.match(said)
    assert quick is None or not quick.actions


def test_a_set_level_is_said_in_your_language():
    assert instant.match("set brightness to 40", lang="hi").reply == "ब्राइटनेस 40 प्रतिशत पर है।"
    assert instant.match("screenshot of an area", lang="mr").reply == "हवा असलेला भाग ड्रॅग करून निवडा."


def test_the_gate_checks_them():
    assert str(parse("brightness 55%")) == "brightness 55" and str(parse("dnd ON")) == "focus on"
    assert str(parse("screenshot")) == "screenshot screen" and str(parse("screenshot the window")) == "screenshot window"
    assert str(parse("locate tax return")) == "findfile tax return"
    for bad in ["brightness 140", "brightness max", "focus maybe", "screenshot my bank", "findfile " + "x" * 81]:
        with pytest.raises(ActionRefused):
            parse(bad)


# ---- brightness --------------------------------------------------------------------------------------


class FakeBrightness:
    def __init__(self, level=0.48):
        self.level, self.set_to = level, []

    def get(self):
        return self.level

    def set(self, level):
        self.set_to.append(round(level, 2))
        self.level = level
        return True


def test_brightness_steps_and_is_put_back(tmp_path):
    acts = make_actions(tmp_path)
    acts.system, acts._brightness = "Darwin", FakeBrightness(0.48)
    assert acts.run("brightness up") is None and acts._brightness.set_to == [0.58]
    acts.run("brightness 20")
    step = acts.journal.last()
    assert step.what.endswith("Brightness: 20") and step.undo == {"kind": "brightness", "level": 0.58}
    assert acts.undo(step) == (True, "") and acts._brightness.set_to[-1] == 0.58
    assert basics.brightness_target("down", 0.05) == 0.0 and basics.brightness_target("up", None) is None


def test_a_screen_it_cant_dim_says_so(tmp_path):
    class Stuck(FakeBrightness):
        def set(self, level):
            return False
    acts = make_actions(tmp_path)
    acts.system, acts._brightness = "Darwin", Stuck()
    assert "external monitor" in acts.run("brightness 50") and acts.journal.last() is None


# ---- Do Not Disturb ---------------------------------------------------------------------------------------


def shortcuts(names, ran):
    def fake_run(argv, timeout=10):
        ran.append(argv)
        out = "\n".join(names) if argv[:2] == ["shortcuts", "list"] else ""
        return subprocess.CompletedProcess(argv, 0, out, "")
    return fake_run


def test_do_not_disturb_through_your_shortcut(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(actions_module, "_run", shortcuts(["Morning", "Do Not Disturb On", "Do not disturb off"], ran))
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    assert acts.run("focus on") == "Do Not Disturb is on." and ["shortcuts", "run", "Do Not Disturb On"] in ran
    step = acts.journal.last()
    assert step.undo == {"kind": "focus", "state": "off"}
    assert acts.undo(step) == (True, "") and ran[-1] == ["shortcuts", "run", "Do not disturb off"]


def test_without_a_shortcut_he_does_it_on_screen(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module, "_run", shortcuts(["Morning"], []))
    a = assistant(tmp_path, control="full")
    a.actions.system = "Darwin"
    a.handle("turn on do not disturb")
    assert a._agent.runs == [(basics.FOCUS_ON_SCREEN["on"], False)]
    assert "no command for that" in a.speaker.said[0] and a.actions.needs_screen == ""


def test_in_point_only_he_says_so_and_leaves_it(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module, "_run", shortcuts([], []))
    a = assistant(tmp_path, control="guide")
    a.actions.system = "Darwin"
    a.handle("dnd on")
    assert a._agent.runs == [] and "Control Center" in a.speaker.said[0]


# ---- screenshots ---------------------------------------------------------------------------------------


def test_a_screenshot_goes_where_yours_go_and_can_be_put_in_the_trash(tmp_path, monkeypatch):
    ran, trashed = [], []

    def fake_run(argv, timeout=10):
        ran.append(argv)
        if argv[0] == "screencapture":
            Path(argv[-1]).write_bytes(b"png")
        if argv[:2] == ["defaults", "read"]:
            return subprocess.CompletedProcess(argv, 0, str(tmp_path / "Shots"), "")
        return subprocess.CompletedProcess(argv, 0, "", "")
    (tmp_path / "Shots").mkdir()
    monkeypatch.setattr(actions_module, "_run", fake_run)
    monkeypatch.setattr(actions_module, "trash", lambda p: (trashed.append(p), True)[1])
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    assert acts.run("screenshot") == "Screenshot saved to Shots."
    shot = next(a for a in ran if a[0] == "screencapture")
    assert shot[:2] == ["screencapture", "-x"] and Path(shot[-1]).parent == tmp_path / "Shots"
    assert Path(shot[-1]).name.startswith("Screenshot ") and acts.journal.last().what.endswith("Took a screenshot")
    assert acts.undo(acts.journal.last()) == (True, "") and trashed == [Path(shot[-1])]


def test_a_cancelled_selection_is_quiet(tmp_path, monkeypatch):
    monkeypatch.setattr(actions_module, "_run", lambda argv, timeout=10: subprocess.CompletedProcess(argv, 1, "", ""))
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    assert acts.run("screenshot selection") is None and acts.journal.last() is None
    assert "Screen Recording" in acts.run("screenshot")


def test_screenshot_names_and_commands(tmp_path):
    t = time.mktime((2026, 12, 25, 10, 30, 12, 0, 0, -1))
    assert basics.screenshot_name(t) == "Screenshot 2026-12-25 at 10.30.12.png"
    p = tmp_path / "s.png"
    assert basics.screenshot_argv("window", p, 4242) == ["screencapture", "-x", "-o", "-l4242", str(p)]
    assert basics.screenshot_argv("window", p, None)[-2] == "-iW"
    assert basics.screenshot_argv("selection", p, None) == ["screencapture", "-x", "-i", str(p)]
    assert basics.screenshot_folder(lambda argv: subprocess.CompletedProcess(argv, 1, "", ""), tmp_path) == \
        tmp_path / "Desktop"


# ---- finding files ----------------------------------------------------------------------------------------


def test_finding_a_file_best_match_first(tmp_path):
    for rel in ["Documents/Budget.xlsx", "Documents/Old/Budget 2019.xlsx", "Downloads/budget-notes.txt",
                "Library/Caches/budget.db", ".hidden/budget.txt", "Desktop/Family budget.numbers"]:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x")
    listing = "\n".join(str(tmp_path / r) for r in ["Library/Caches/budget.db", "Downloads/budget-notes.txt",
                                                     "Documents/Old/Budget 2019.xlsx", "Documents/Budget.xlsx",
                                                     ".hidden/budget.txt", "Desktop/Family budget.numbers"])
    found = basics.find_files("budget", lambda argv: subprocess.CompletedProcess(argv, 0, listing, ""), tmp_path)
    names = [f.path.name for f in found]
    assert names[0] == "Budget.xlsx" and "budget.db" not in names and "budget.txt" not in names
    assert set(names[1:3]) == {"Budget 2019.xlsx", "budget-notes.txt"} and names[-1] == "Family budget.numbers"


def test_the_best_match_is_shown_in_finder_and_said(tmp_path, monkeypatch):
    ran = []
    doc = tmp_path / "Tax 2025.pdf"
    monkeypatch.setattr(actions_module, "_run", lambda argv, timeout=10: (ran.append(argv),
                        subprocess.CompletedProcess(argv, 0, "", ""))[1])
    monkeypatch.setattr(basics, "find_files", lambda q, run: [basics.Found(doc, 3), basics.Found(doc, 2)])
    acts = make_actions(tmp_path)
    acts.system = "Darwin"
    said = acts.run("findfile tax pdf")
    assert said.startswith("Found Tax 2025.pdf, in ") and ", and 1 more like it." in said
    assert ["open", "-R", str(doc)] in ran
    monkeypatch.setattr(basics, "find_files", lambda q, run: [])
    acts.lang = "hinglish"
    assert acts.run("findfile passport") == "Aapke home folder mein passport naam ki koi file nahi mili."
