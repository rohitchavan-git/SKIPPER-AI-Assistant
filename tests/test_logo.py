"""SKIPPER's logo: his capsule, his dot and the waveform of "Rohit Chavan" spoken (docs/brand)."""

import ast
import shutil
import sys
from pathlib import Path

import pytest

from skipper.app import bundle

mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="draws with AppKit and iconutil")
BRAND = Path(__file__).resolve().parents[1] / "docs" / "brand"


def constant(name: str):
    tree = ast.parse((BRAND / "make_logo.py").read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == name:
            return ast.literal_eval(node.value)
    raise KeyError(name)


def test_the_icon_pictures_ship_with_skipper():
    from PIL import Image

    assert Image.open(bundle.ICONS / "icon.png").size == (1024, 1024)
    assert Image.open(bundle.ICONS / "icon-small.png").size == (128, 128)


def test_small_sizes_use_the_clearer_picture():
    sizes = bundle.iconset_sizes()
    assert len(sizes) == 10 and {name for name, _, _ in sizes} >= {"icon_16x16.png", "icon_512x512@2x.png"}
    assert all(picture == ("icon.png" if px >= 128 else "icon-small.png") for _, px, picture in sizes)
    assert ("icon_32x32@2x.png", 64, "icon-small.png") in sizes and ("icon_128x128.png", 128, "icon.png") in sizes


def test_the_waveform_is_the_name_in_every_size():
    full, small = constant("LEVELS"), constant("LEVELS_SMALL")
    assert (len(full), len(small)) == (15, 7)
    assert max(full) == max(small) == 1.0  # each relative to its loudest part
    assert full[5] == full[6] == 0.14  # the pause between रोहित and चव्हाण
    assert constant("NAME") == "रोहित चव्हाण"
    from skipper.app import ui

    assert ui.MENU_BAR_LEVELS == small  # the menu bar draws the same measurement as the small icon


@mac_only
@pytest.mark.skipif(shutil.which("iconutil") is None, reason="needs macOS's iconutil")
def test_make_icon_builds_an_icns_from_the_pictures(tmp_path):
    target = tmp_path / "SKIPPER.icns"
    bundle.make_icon(target)
    assert target.read_bytes()[:4] == b"icns" and target.stat().st_size > 50_000


@mac_only
def test_the_menu_bar_shows_her_dot_and_the_name_as_a_template():
    from skipper.app.ui import menu_bar_icon

    image = menu_bar_icon()
    assert image.isTemplate() and image.size().height == 18 and 20 <= image.size().width <= 30
    assert image.accessibilityDescription() == "SKIPPER"
