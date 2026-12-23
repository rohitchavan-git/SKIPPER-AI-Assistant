"""Skydive's look: the panel is a blue glass capsule until something has been said."""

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


def test_captions_pointer_and_steps_are_drawn_in_glass():
    from friday.screen import caption, drawing, overlay
    from friday.screen.guide import GuideStep, render_png

    png, w, h = drawing.caption_png("बॉस, टाइमर लावते.", "Friday", 600, 5, caption.ACCENT)
    assert png.startswith(b"\x89PNG") and w > 100 and h > 40
    label, *_ = drawing.label_png("Click Reserve a table", 30, overlay.ACCENT)
    assert label.startswith(b"\x89PNG")
    assert render_png([GuideStep(110, 150, "Click File", 1)], 0, 700, 300).startswith(b"\x89PNG")
