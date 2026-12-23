"""The looks (theme.py): parchment by default, your monogram and motto, and drawing in every look."""

import sys

import pytest

from friday import theme
from friday.app.settings import SETTINGS
from friday.config import Config


def test_parchment_is_the_default_and_unknown_names_get_it_too(monkeypatch):
    monkeypatch.delenv("FRIDAY_THEME", raising=False)
    assert theme.current().name == "parchment"
    assert theme.current("Walnut").name == "walnut"
    assert theme.current("sepia").name == "parchment"
    monkeypatch.setenv("FRIDAY_THEME", "modern")
    assert theme.current().name == "modern"
    assert Config().theme == "parchment"


def test_the_vintage_looks_use_classic_type_and_modern_keeps_the_original():
    for t in (theme.PARCHMENT, theme.WALNUT):
        assert t.classic and t.title_font == "Didot-Bold" and t.body_font == "Baskerville"
    assert not theme.MODERN.classic and theme.MODERN.accent == (255, 43, 179)


def test_your_monogram():
    assert theme.monogram("", full_name="Asha Patil") == "AP"
    assert theme.monogram("", full_name="asha") == "A"
    assert theme.monogram("", full_name="Dr. Asha Rani Patil") == "DA"
    assert theme.monogram("rc") == "RC"
    assert theme.monogram("abcd") == "ABC"
    assert theme.monogram("रो") == "रो"  # other scripts are kept as written
    assert theme.monogram("", full_name="") == ""


def test_your_motto():
    assert theme.motto("") == "At your service."
    assert theme.motto("  Always   ready ") == "Always ready"
    assert theme.motto("none") == ""


def test_the_look_is_a_setting():
    look = next(s for s in SETTINGS if s.field == "theme")
    assert [v for _, v in look.choices] == ["parchment", "walnut", "modern"]


@pytest.mark.skipif(sys.platform != "darwin", reason="drawn by macOS")
@pytest.mark.parametrize("name", ["parchment", "walnut", "modern"])
def test_captions_and_the_pointer_draw_in_every_look(name):
    from friday.screen import drawing

    t = theme.current(name)
    png, w, h = drawing.caption_png("बॉस, टाइमर लावते. Your table is reserved.", "Friday", 600, 5, look=t)
    assert png.startswith(b"\x89PNG") and 100 < w <= 600 and h > 40
    label, lw, lh, cx, cy = drawing.label_png("Click Reserve", 30, look=t)
    assert label.startswith(b"\x89PNG") and lw > 60 and cx == 36
