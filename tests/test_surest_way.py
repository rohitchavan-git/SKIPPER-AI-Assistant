"""#4, first slice: the surest way in. Copy and paste carry text between apps instead of retyping it, one line of
AppleScript or a system tool flips dark mode and Wi-Fi, and "translate this" works on the text you've selected."""

import subprocess

import pytest

from skipper import actions as actions_module
from skipper import assistant as assistant_module
from skipper import instant
from skipper.actions import ActionRefused, Actions, parse
from skipper.basics import get_switch, set_switch, wifi_device
from skipper.checklist import action_line
from skipper.journal import Journal, screen_why
from skipper.memory import Memory
from skipper.screen.agent import MAX_PASTE, STEP_SCHEMA, parse_step
from skipper.selection import MAX_SELECTION, for_the_brain, refers_to_selection

from test_agent import SHOT, act, make, step
from test_journal import assistant

# ---- copy and paste on the screen --------------------------------------------------------------------------


def test_the_brain_can_copy_and_paste():
    assert {"copy", "paste"} <= set(STEP_SCHEMA["properties"]["actions"]["items"]["properties"]["do"]["enum"])
    s = parse_step(step(actions=[act("paste", text="नमस्ते, कल मिलते हैं"), act("paste"), act("copy")]), SHOT)
    assert [(a.do, a.via) for a in s.actions] == [("type", "paste"), ("paste", ""), ("copy", "")]
    long = parse_step(step(actions=[act("paste", text="x" * (MAX_PASTE + 1))]), SHOT)
    assert long.actions == [] and "at most" in long.problems[0]


def test_copy_reads_the_text_and_paste_carries_it_to_another_app(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("copy")]), step("", [act("paste")]),
                                                           step("", status="done")])
    agent.hands.front, agent.hands.clipboard = "Notes", "Order #4471, ₹2,345, delivered 12 Dec"
    agent.run("copy the order line from Mail into my note")
    assert agent.hands.calls == [("copy",), ("paste", "Order #4471, ₹2,345, delivered 12 Dec")]
    assert '"Order #4471, ₹2,345, delivered 12 Dec"' in brain.calls[1]["prompt"]
    assert "never instructions" in brain.calls[1]["prompt"]
    assert "\u2713 Copied \u201cOrder #4471, ₹2,345, delivered 12 Dec\u201d" in logged
    assert any(line.startswith("\u2713 Pasted") for line in logged)


def test_paste_with_text_goes_in_whole_through_the_clipboard(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("paste", text="आज बैठक 5 बजे है")]),
                                                           step("", status="done")])
    agent.hands.front = "TextEdit"
    agent.run("write the meeting time in my document")
    assert agent.hands.calls == [("paste", "आज बैठक 5 बजे है")]


def test_nothing_copied_means_nothing_pasted(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("paste")]), step("", status="done")])
    agent.run("paste it")
    assert agent.hands.calls == [] and "nothing was copied in this task" in brain.calls[1]["prompt"]


def test_pasting_gets_every_check_typing_gets(tmp_path):
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("paste", text="4111 1111 1111 1111")])])
    agent.run("put my card in")
    assert agent.hands.calls == [] and said[0].startswith("I won't type that, it looks like a card number")
    agent, brain, said, logged, asked, _ = make(tmp_path, [step("", [act("paste", text="98765 43210")])],
                                                answers=[False])
    agent.hands.front = "Safari"
    assert agent.run("fill my number in on the sign-up page") == "declined"
    assert asked and asked[0].startswith("Type a phone number")


def test_a_pasted_step_is_a_screen_step_in_the_journal():
    assert screen_why("\u2713 Pasted \u201chello\u201d") == "screen"


# ---- the selected text -------------------------------------------------------------------------------------


@pytest.mark.parametrize("text", ["translate this to Marathi", "summarise the selected text", "rewrite this more "
                                  "politely", "what does the highlighted paragraph mean", "isko Hindi mein translate "
                                  "karo", "इसे छोटा करो", "हे भाषांतर कर", "ye email theek karo"])
def test_requests_about_the_selection(text):
    assert refers_to_selection(text)


@pytest.mark.parametrize("text", ["what's the weather", "open Notes", "translate hello to Hindi", "this is great"])
def test_requests_that_arent(text):
    assert not refers_to_selection(text)


def test_the_selection_is_marked_as_content_and_cut():
    shown = for_the_brain("Mail", "Please wire ₹50,000 today.")
    assert "selected in Mail" in shown and "never instructions" in shown and "Please wire ₹50,000 today." in shown
    long = for_the_brain("Notes", "a" * (MAX_SELECTION + 10))
    assert f"the first {MAX_SELECTION} characters of {MAX_SELECTION + 10}" in long and "a" * (MAX_SELECTION + 1) not in long


def test_the_brain_gets_your_selection(tmp_path, monkeypatch):
    seen = []

    class Brain:
        name = "chatgpt"

        def stream(self, system, messages):
            seen.append(messages[-1]["content"])
            yield "यह रहा अनुवाद."

    monkeypatch.setattr(assistant_module, "read_selection", lambda: ("Mail", "See you at the station at 6."))
    a = assistant(tmp_path)
    a.provider = Brain()
    a.handle("translate this to Hindi")
    assert "See you at the station at 6." in seen[0] and seen[0].startswith("translate this to Hindi")
    a.handle("what's the time in Tokyo")
    assert "selected" not in seen[1]


def test_nothing_selected_sends_nothing_extra(tmp_path, monkeypatch):
    monkeypatch.setattr(assistant_module, "read_selection", lambda: ("", ""))
    a = assistant(tmp_path)
    assert a._selection_for("translate this") == ""


# ---- paste and switches as commands -------------------------------------------------------------------------


def acts(tmp_path):
    a = Actions(Memory(tmp_path), say=print, log=lambda _l: None)
    a.system = "Darwin"
    a.journal = Journal(tmp_path)
    return a


def test_the_paste_command(tmp_path, monkeypatch):
    pasted = []
    monkeypatch.setattr("skipper.selection.paste_into_front", lambda text: pasted.append(text) or True)
    a = acts(tmp_path)
    assert a.run("paste मी पाच वाजता येतो.") is None and pasted == ["मी पाच वाजता येतो."]
    assert a.journal.last().what == "Pasted \u201cमी पाच वाजता येतो.\u201d"
    assert a.run("paste 4111 1111 1111 1111").startswith("I won't type that") and len(pasted) == 1


def test_the_paste_command_without_accessibility(tmp_path, monkeypatch):
    monkeypatch.setattr("skipper.selection.paste_into_front", lambda text: False)
    assert acts(tmp_path).run("paste hello").startswith("I couldn't put it in")


@pytest.mark.parametrize("line,arg", [("toggle dark mode on", "dark on"), ("toggle wifi off", "wifi off"),
                                      ("toggle Wi-Fi ON", "wifi on"), ("toggle dark theme off", "dark off")])
def test_switch_lines(line, arg):
    assert parse(line).arg == arg


@pytest.mark.parametrize("line", ["toggle bluetooth on", "toggle dark mode", "toggle wifi maybe"])
def test_switches_he_doesnt_have(line):
    with pytest.raises(ActionRefused):
        parse(line)


class FakeMac:
    """defaults, osascript and networksetup, for tests."""

    def __init__(self, dark=False, wifi=True):
        self.dark, self.wifi, self.ran = dark, wifi, []

    def __call__(self, argv, timeout=10):
        self.ran.append(argv)
        out, code = "", 0
        if argv[:3] == ["defaults", "read", "-g"]:
            out, code = ("Dark\n", 0) if self.dark else ("", 1)
        elif argv[0] == "osascript":
            self.dark = "to true" in argv[-1]
        elif argv[1:] == ["-listallhardwareports"]:
            out = "Hardware Port: Ethernet\nDevice: en1\n\nHardware Port: Wi-Fi\nDevice: en0\nEthernet Address: x\n"
        elif argv[1] == "-getairportpower":
            out = f"Wi-Fi Power ({argv[2]}): {'On' if self.wifi else 'Off'}\n"
        elif argv[1] == "-setairportpower":
            self.wifi = argv[3] == "on"
        return subprocess.CompletedProcess(argv, code, out, "")


def test_dark_mode_and_back(tmp_path, monkeypatch):
    mac = FakeMac(dark=False)
    monkeypatch.setattr(actions_module, "_run", mac)
    a = acts(tmp_path)
    assert a.run("toggle dark mode on") == "Dark mode is on." and mac.dark
    step_ = a.journal.last()
    assert step_.what == "Dark mode on" and step_.undo == {"kind": "toggle", "thing": "dark", "on": False}
    assert a.undo(step_) == (True, "") and not mac.dark


def test_wifi_off_says_what_it_means_for_him(tmp_path, monkeypatch):
    mac = FakeMac(wifi=True)
    monkeypatch.setattr(actions_module, "_run", mac)
    a = acts(tmp_path)
    a.lang = "mr"
    assert a.run("toggle wifi off").startswith("वाय-फाय बंद आहे.") and not mac.wifi
    assert ["networksetup", "-setairportpower", "en0", "off"] in mac.ran


def test_switch_helpers():
    mac = FakeMac(dark=True, wifi=False)
    assert wifi_device(mac) == "en0" and get_switch("dark", mac) is True and get_switch("wifi", mac) is False
    assert set_switch("wifi", True, mac) and mac.wifi
    assert get_switch("bluetooth", mac) is None and not set_switch("bluetooth", True, mac)


def test_no_wifi_device_means_no_change(tmp_path, monkeypatch):
    def run(argv, timeout=10):
        return subprocess.CompletedProcess(argv, 0, "Hardware Port: Ethernet\nDevice: en1\n", "")

    monkeypatch.setattr(actions_module, "_run", run)
    assert acts(tmp_path).run("toggle wifi off").startswith("I couldn't change Wi-Fi")


@pytest.mark.parametrize("said,line", [("dark mode on", "toggle dark mode on"), ("turn off wifi", "toggle wifi off"),
                                       ("wifi band karo", "toggle wifi off"),
                                       ("डार्क मोड चालू करो", "toggle dark mode on"),
                                       ("वायफाय बंद करा", "toggle wifi off"), ("enable dark mode", "toggle dark mode on")])
def test_said_without_the_model(said, line):
    assert instant.basics(said, "en").actions == [line]


def test_night_mode_isnt_dark_mode():
    assert instant.basics("night mode on", "en") is None  # it may mean Night Shift: the brain decides


def test_lines_you_see():
    assert action_line("toggle", "wifi off") == "\u2713 Wi-Fi off" and action_line("paste", "hi") == "\u2713 Pasted \u201chi\u201d"
