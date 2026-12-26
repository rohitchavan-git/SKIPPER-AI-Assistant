"""Siri's look: the panel is a dark glass bar with an orb until something has been said. And nothing
SKIPPER draws on screen ends up in the screenshots his brain reads."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="draws with AppKit")


@pytest.fixture
def panel():
    from AppKit import NSApplication

    NSApplication.sharedApplication()
    from skipper.app import ui

    p = ui.PanelUI.alloc().init()
    yield p
    p.status_item.statusBar().removeStatusItem_(p.status_item)  # the menu bar icon it made


def test_a_fresh_panel_is_just_the_bar_with_the_orb(panel):
    from skipper.app import ui

    panel.set_state("idle")
    assert panel.box.compact and panel.panel.frame().size.height == ui.INPUT_H + 10
    assert panel.field.placeholderAttributedString().string() == "Ask anything"
    assert panel.name_label.isHidden() and not panel.mic_button.isHidden()
    assert panel.mic_button.superview() is panel.box  # the round button sits inside the capsule
    orb, field = panel.orb.frame(), panel.field.frame()
    assert orb.origin.x + orb.size.width <= panel.box.frame().origin.x + field.origin.x  # the orb isn't under the text


def test_while_you_talk_it_is_the_orb_your_words_and_two_buttons(panel):
    from skipper.app import ui

    did = []
    panel.controller = type("C", (), {"stop_listening": lambda self: did.append("done"),
                                      "stop": lambda self: did.append("cancel"), "busy": True, "talking": False})()
    panel.you("the last request")
    panel.her("Its answer.")
    panel.set_state("listening")
    assert panel.orb.frame().size.width == ui.ORB_BIG and panel.box.isHidden()
    assert panel.you_label.isHidden() and panel.reply_label.isHidden()  # room for this request
    panel.hearing("open Notes")
    assert not panel.you_label.isHidden() and panel.you_label.stringValue().startswith("open Notes")
    panel.level(0.8)
    assert panel.orb.orb.level == 0.8
    panel.done_button.performClick_(None)
    panel.orb.mouseDown_(None)  # clicking the orb says the same
    panel.cancel_button.performClick_(None)
    assert did == ["done", "done", "cancel"]
    panel.set_state("thinking")
    assert panel.done_button.isHidden() and panel.cancel_button.isHidden() and not panel.box.isHidden()
    assert panel.done_button.keyEquivalent() == ""  # Return is the field's again


def test_the_light_around_the_orb_fades_out(panel):
    """It was a flat purple ring with a hard edge in the first pictures from a Mac."""
    panel.set_state("listening")
    panel.orb.orb.hear(0.8)
    for _ in range(15):
        panel.orb.orb.step(1 / 30)
    rep = panel.orb.bitmapImageRepForCachingDisplayInRect_(panel.orb.bounds())
    panel.orb.cacheDisplayInRect_toBitmapImageRep_(panel.orb.bounds(), rep)
    wide, middle = rep.pixelsWide(), rep.pixelsHigh() // 2

    def light(out: float) -> float:  # 0: the middle of the orb, 1: the edge of its view
        return rep.colorAtX_y_(int(wide * (0.5 + out / 2)) - 1, middle).alphaComponent()

    assert light(0.86) > 0.1 and light(0.98) < light(0.86) / 3


def test_it_grows_once_you_ask_and_shows_stop_while_she_works(panel):
    panel.set_state("idle")
    panel.you("open Notes")
    assert not panel.box.compact and not panel.name_label.isHidden()
    panel.set_state("acting")
    assert panel.stop_button.superview() is panel.box and not panel.stop_button.isHidden()
    assert panel.mic_button.isHidden()
    assert "take over" in panel.state_label.stringValue()


def test_a_money_question_says_to_click_yes(panel):
    """A spoken yes never spends money, so the panel doesn't tell you to say yes (review N2)."""
    panel.voice = True
    panel.set_state("asking")
    panel.ask("Send it to Mom?")
    assert panel.state_label.stringValue() == "Say yes or no, or click"
    panel.ask('Click "Pay ₹499"? It spends money.')
    assert panel.state_label.stringValue() == "Click Yes to pay, or say no"


def test_while_she_asks_you_can_still_type_and_return_never_says_yes(panel):
    """F8 / review S6: the field stays ("no, the red one"), Yes and No sit above it, no key presses Yes."""
    answers = []
    panel.controller = type("C", (), {"answer": lambda self, yes: answers.append(yes), "busy": True})()
    panel.set_state("acting")
    panel.you("send the mail")
    panel.set_state("asking")
    panel.ask("Send it to Mom?")
    assert not panel.box.isHidden() and not panel.field.isHidden() and panel.field.isEditable()
    assert not panel.yes_button.isHidden() and not panel.no_button.isHidden()
    assert panel.yes_button.frame().origin.y < panel.box.frame().origin.y  # above the field (flipped view)
    assert panel.yes_button.keyEquivalent() == "" and panel.no_button.keyEquivalent() == ""
    assert "no, the red one" in panel.field.placeholderAttributedString().string()
    assert not panel.stop_button.isHidden()  # Stop still ends the whole task
    panel.field.setStringValue_("half typed")
    panel.escape()
    assert answers == [False] and panel.field.stringValue() == ""  # Esc is No


def test_your_turn_shows_carry_on_and_return_carries_on(panel):
    """F7 / review S1: "Your turn · Carry on (Return) or Stop"; the panel takes clicks again."""
    went = []
    panel.controller = type("C", (), {"carry_on": lambda self: went.append(1) or True, "busy": True,
                                      "submit": lambda self, text: False})()
    panel.set_state("acting")
    panel.you("make a grocery note")
    panel.set_state("paused")
    assert "Your turn" in panel.state_label.stringValue()
    assert not panel.carry_on_button.isHidden() and panel.carry_on_button.keyEquivalent() == "\r"
    assert panel.yes_button.isHidden() and not panel.stop_button.isHidden()
    assert not panel.panel.ignoresMouseEvents()  # you can click Carry on or Stop
    panel.field.setStringValue_("")
    panel.submit_(None)
    assert went == [1]


def test_captions_pointer_and_steps_are_drawn_in_glass():
    from skipper.screen import caption, drawing, overlay
    from skipper.screen.guide import GuideStep, render_png

    png, w, h = drawing.caption_png("बॉस, टाइमर लावतो.", "Skipper", 600, 5, caption.ACCENT)
    assert png.startswith(b"\x89PNG") and w > 100 and h > 40
    label, *_ = drawing.label_png("Click Reserve a table", 30, overlay.ACCENT)
    assert label.startswith(b"\x89PNG")
    assert render_png([GuideStep(110, 150, "Click File", 1)], 0, 700, 300).startswith(b"\x89PNG")


class _Panel:
    """Records how a helper builds its window, instead of putting one on screen."""

    made: list = []

    def __init__(self, hidden_from_screenshots: bool = True) -> None:
        _Panel.made.append(hidden_from_screenshots)

    def show(self, *a) -> None: ...

    def pump(self, seconds: float) -> None: ...

    def hide(self) -> None: ...


def test_the_brain_never_sees_her_own_caption_or_rings(monkeypatch):
    """Review M8: the caption was in the screenshot he was given, over what he had to read."""
    import inspect

    from skipper.screen import appkit, caption, overlay

    real = appkit.FloatingPanel  # before the stand-in replaces it
    assert inspect.signature(real.__init__).parameters["hidden_from_screenshots"].default is True  # any new one too
    _Panel.made = []
    monkeypatch.setattr(appkit, "FloatingPanel", _Panel)
    monkeypatch.setattr(caption, "serve", lambda panel, fd, name, where=None: None)
    caption.main(["caption", "Skipper"], 0)
    overlay._show_mac(100, 100, "Click File", 0)  # pointing at something
    overlay._show_mac(100, 100, "", 0)  # the quick ring where he pressed
    assert _Panel.made == [True, True, True]


def test_the_brain_never_sees_her_own_guide_steps():
    from AppKit import NSApplication
    from Foundation import NSMakeRect

    from skipper.screen import guide

    NSApplication.sharedApplication()
    panel = guide.make_panel(NSMakeRect(0, 0, 400, 300))
    assert panel.sharingType() == 0 and panel.ignoresMouseEvents()


def test_settings_fit_on_a_small_screen_and_show_every_note_in_full(panel):
    """The settings window was 960 points tall on a 900-point screen, and three notes were cut off."""
    from Foundation import NSMakeRect

    from skipper.app import ui
    from skipper.app.settings import SETTINGS

    panel.settings_window = panel._build_settings()
    free = NSMakeRect(0, 70, 1280, 600)  # a small display's room between the Dock and the menu bar
    panel._place_settings(free)
    f = panel.settings_window.frame()
    assert free.origin.y <= f.origin.y and f.origin.y + f.size.height <= free.origin.y + free.size.height
    assert 0 <= f.origin.x and f.origin.x + f.size.width <= 1280
    scroll = panel.settings_window.contentView()
    assert scroll.documentView().frame().size.height > scroll.contentSize().height  # the rest scrolls

    fields = {v.stringValue(): v for v in scroll.documentView().subviews() if hasattr(v, "stringValue")}
    pops = [panel.popups[s.field][0] for s in SETTINGS]
    for s, next_pop in zip(SETTINGS, pops[1:] + [None]):
        name = fields[s.label]  # "Keep the keyboard in SKIPPER" was cut to "Keep the keyboard"
        assert name.frame().size.height >= ui.text_height(name, name.frame().size.width)
        if not s.note:
            continue
        note = fields[s.note].frame()
        assert note.size.height >= ui.text_height(fields[s.note], ui.SETTINGS_NOTE_W)  # every line shows
        if next_pop is not None:
            assert next_pop.frame().origin.y >= note.origin.y + note.size.height  # and nothing sits on it
