"""Skydive's look: the panel is a blue glass capsule until something has been said. And nothing
FRIDAY draws on screen ends up in the screenshots her brain reads."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="draws with AppKit")


@pytest.fixture
def panel():
    from AppKit import NSApplication

    NSApplication.sharedApplication()
    from friday.app import ui

    p = ui.PanelUI.alloc().init()
    yield p
    p.status_item.statusBar().removeStatusItem_(p.status_item)  # the menu bar icon it made


def test_a_fresh_panel_is_just_the_talk_or_type_capsule(panel):
    from friday.app import ui

    panel.set_state("idle")
    assert panel.box.compact and panel.panel.frame().size.height == ui.INPUT_H + 10
    assert panel.field.placeholderAttributedString().string() == "Talk or type"
    assert panel.name_label.isHidden() and not panel.mic_button.isHidden()
    assert panel.mic_button.superview() is panel.box  # the round button sits inside the capsule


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


def test_captions_pointer_and_steps_are_drawn_in_glass():
    from friday.screen import caption, drawing, overlay
    from friday.screen.guide import GuideStep, render_png

    png, w, h = drawing.caption_png("बॉस, टाइमर लावते.", "Friday", 600, 5, caption.ACCENT)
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
    """Review M8: the caption was in the screenshot she was given, over what she had to read."""
    import inspect

    from friday.screen import appkit, caption, overlay

    real = appkit.FloatingPanel  # before the stand-in replaces it
    assert inspect.signature(real.__init__).parameters["hidden_from_screenshots"].default is True  # any new one too
    _Panel.made = []
    monkeypatch.setattr(appkit, "FloatingPanel", _Panel)
    monkeypatch.setattr(caption, "serve", lambda panel, fd, name, where=None: None)
    caption.main(["caption", "Friday"], 0)
    overlay._show_mac(100, 100, "Click File", 0)  # pointing at something
    overlay._show_mac(100, 100, "", 0)  # the quick ring where she pressed
    assert _Panel.made == [True, True, True]


def test_the_brain_never_sees_her_own_guide_steps():
    from AppKit import NSApplication
    from Foundation import NSMakeRect

    from friday.screen import guide

    NSApplication.sharedApplication()
    panel = guide.make_panel(NSMakeRect(0, 0, 400, 300))
    assert panel.sharingType() == 0 and panel.ignoresMouseEvents()
