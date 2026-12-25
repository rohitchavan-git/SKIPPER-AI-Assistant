"""F6, say less and show more: Boss once per request and बॉस in Devanagari (review M5, L5), one opener and
quiet steps (S4), "✓ Opened Notes" instead of "open_app Notes" (S3), guide marks that read on any background
with pending steps dashed (S7)."""

import io
import sys

import pytest

from skipper.assistant import Assistant
from skipper.checklist import action_line, keys_label, screen_line
from skipper.config import Config
from skipper.console import Console
from skipper.languages import fit_title
from skipper.memory import Memory
from skipper.screen.agent import build_prompt, build_system
from skipper.screen.guide import parse

from test_agent import make, step, act  # the screen agent's test helpers


def test_boss_once_per_request_and_in_devanagari():
    said, named = fit_title("On it, Boss.", "Boss", False)
    assert said == "On it, Boss." and named
    assert fit_title("Boss, I'll open the folder and count its files.", "Boss", True)[0] == \
        "I'll open the folder and count its files."
    assert fit_title("Boss, the folder has 7 files, Boss.", "Boss", True)[0] == "The folder has 7 files."
    assert fit_title("Boss, Calculator खोलता हूँ।", "Boss", False)[0] == "बॉस, Calculator खोलता हूँ।"
    assert fit_title("बॉस, अब 1250 गुणा 12…", "Boss", True)[0] == "अब 1250 गुणा 12…"
    assert fit_title("Bossa nova is playing.", "Boss", True) == ("Bossa nova is playing.", True)
    assert fit_title("Done, Sir.", "Sir", False) == ("Done, Sir.", True)


class Speaker:
    def __init__(self):
        self.said = []

    def say(self, text):
        self.said.append(text)

    def wait(self):
        pass


class Brain:
    name = "chatgpt"

    def __init__(self, text):
        self.text = text

    def stream(self, system, messages):
        yield self.text


def test_the_screen_agent_hears_the_opener_and_says_boss_no_more(tmp_path):
    a = Assistant(Config(home=tmp_path), Brain("On it, Boss.\n>> screen count the files in Evals"), Speaker(),
                  Memory(tmp_path), Console("Skipper", stream=io.StringIO()))
    heard = []

    class Agent:
        def run(self, task, look=False, language=""):
            heard.append(self.heard)
            a.say("Boss, I'll open the folder and count its files.")
            a.say("Boss, the folder has 7 files.")
            return "done"

    a._agent = Agent()
    a._agent.heard = a._agent.outside = ""
    a.handle("how many files are in Evals?")
    assert heard == ["On it, Boss."]
    assert a.speaker.said == ["On it, Boss.", "I'll open the folder and count its files.", "The folder has 7 files."]
    a.speaker.said.clear()
    a.handle("and in Downloads?")  # a new request: Boss is allowed once again
    assert a.speaker.said[0] == "On it, Boss."
    assert a.say("Yes, Boss?") is None and a.speaker.said[-1] == "Yes, Boss?"  # between requests: as it is


def test_the_rules_ask_for_one_opener_quiet_steps_and_one_result(tmp_path):
    rules = build_system(Config(home=tmp_path), "live")
    assert "use it at most once in a task" in rules and "write बॉस" in rules
    assert "Leave it empty for ordinary steps" in rules
    assert "Leave it empty for ordinary steps" not in build_system(Config(home=tmp_path), "guide")  # says guide you
    from skipper.screen.capture import Shot

    shot = Shot(b"", "image/png", 100, 100, 100, 100)
    assert 'already heard you say: "On it, Boss."' in build_prompt("t", 1, [], shot, 10, heard="On it, Boss.")
    assert "already heard" not in build_prompt("t", 1, [], shot, 10)


def test_a_checklist_not_action_names(tmp_path):
    assert action_line("open_app", "Notes") == "✓ Opened Notes"
    assert action_line("open_url", "https://www.amazon.in/s?k=mug") == "✓ Opened amazon.in"
    assert screen_line("type", "Order #1042 total: ₹2,345") == "✓ Typed “Order #1042 total: ₹2,345”"
    assert screen_line("click", target="Save") == "✓ Clicked “Save”"
    assert screen_line("keys", "cmd+shift+4") == "✓ Pressed ⇧⌘4" and keys_label("return") == "Return"
    assert screen_line("wait") == screen_line("move") == screen_line("point") == ""
    agent, _, said, logged, *_ = make(tmp_path, [step("", [act("type", text="Groceries"), act("keys", text="cmd+s"),
                                                          act("wait", amount=0)], "done")], control="live")
    agent.run("save a note")
    assert "✓ Typed “Groceries”" in logged and "✓ Pressed ⌘S" in logged
    assert not any(line.startswith(("type ", "press ", "wait")) for line in logged)


def test_guide_steps_carry_their_halo():
    steps, _, _ = parse('{"steps": [{"x": 1, "y": 2, "label": "Click File", "halo": "dark"}, '
                        '{"x": 3, "y": 4, "halo": "purple"}]}')
    assert [s.halo for s in steps] == ["dark", ""]


@pytest.mark.skipif(sys.platform != "darwin", reason="reads the picture with AppKit")
def test_the_halo_suits_what_is_behind_the_mark():
    from AppKit import NSApplication, NSBitmapImageRep, NSColor, NSImage, NSMakeRect, NSPNGFileType, NSRectFill

    from skipper.screen.drawing import halos

    NSApplication.sharedApplication()
    img = NSImage.alloc().initWithSize_((200, 100))
    img.lockFocus()
    NSColor.whiteColor().set()
    NSRectFill(NSMakeRect(0, 0, 100, 100))
    NSColor.blackColor().set()
    NSRectFill(NSMakeRect(100, 0, 100, 100))
    img.unlockFocus()
    rep = NSBitmapImageRep.imageRepWithData_(img.TIFFRepresentation())
    k = rep.pixelsWide() / 200
    png = bytes(rep.representationUsingType_properties_(NSPNGFileType, None))
    assert halos(png, [(50 * k, 50 * k), (150 * k, 50 * k)], 20 * k) == ["dark", "light"]
    assert halos(b"not a picture", [(1, 1)], 5) == []
