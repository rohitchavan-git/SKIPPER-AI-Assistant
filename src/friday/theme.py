"""How FRIDAY looks: the colours and type of her panel, captions, pointer and guide steps.

    parchment  cream paper and ink-brown serif type in a brass double frame; your monogram
               pressed into an oxblood seal (the default)
    walnut     the same look at night: parchment-coloured type on dark walnut
    modern     the original look: dark glass, the system font and a pink accent

FRIDAY_THEME picks one. Your own touch: FRIDAY_MONOGRAM (up to three letters on the seal; by
default the initials of your Mac account's name) and FRIDAY_MOTTO (a short line in the panel
while she's idle; "none" for no line). The caption, pointer and guide helpers inherit the same
environment, so they follow the same settings.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

RGB = tuple[int, int, int]
DEFAULT = "parchment"
DEFAULT_MOTTO = "At your service."


@dataclass(frozen=True)
class Theme:
    name: str
    paper: RGB  # the ground of the panel and the caption
    paper_alpha: float
    field: RGB  # where you type
    ink: RGB  # her words
    faded: RGB  # everything quieter: your words, what she's doing, her actions
    accent: RGB  # the pointer's ring, the waveform, the guide's arrows
    frame: RGB  # the border
    frame_alpha: float
    seal: RGB  # the disc behind your monogram (a plain dot in the modern look)
    seal_ink: RGB  # the monogram, and the numbers on guide steps
    done: RGB  # a guide step you have followed
    radius: float  # corners
    classic: bool  # serif type, a double frame with ornaments, the seal
    title_font: str = ""  # PostScript names; "" is the system font
    body_font: str = ""
    italic_font: str = ""
    type_font: str = ""  # what you type, and the log of her actions: a typewriter


_CLASSIC_TYPE = dict(title_font="Didot-Bold", body_font="Baskerville", italic_font="Baskerville-Italic",
                     type_font="AmericanTypewriter")

PARCHMENT = Theme(
    "parchment", paper=(244, 236, 216), paper_alpha=0.98, field=(234, 222, 195), ink=(52, 38, 26),
    faded=(118, 96, 72), accent=(150, 30, 40), frame=(158, 118, 50), frame_alpha=1.0, seal=(126, 28, 34),
    seal_ink=(247, 233, 202), done=(46, 104, 62), radius=4, classic=True, **_CLASSIC_TYPE)
WALNUT = Theme(
    "walnut", paper=(41, 31, 24), paper_alpha=0.97, field=(58, 45, 35), ink=(241, 229, 203),
    faded=(186, 162, 126), accent=(206, 158, 74), frame=(180, 138, 66), frame_alpha=1.0, seal=(128, 30, 36),
    seal_ink=(241, 226, 192), done=(118, 168, 104), radius=4, classic=True, **_CLASSIC_TYPE)
MODERN = Theme(
    "modern", paper=(24, 24, 27), paper_alpha=0.97, field=(44, 44, 48), ink=(255, 255, 255),
    faded=(160, 160, 170), accent=(255, 43, 179), frame=(255, 255, 255), frame_alpha=0.08, seal=(255, 43, 179),
    seal_ink=(255, 255, 255), done=(52, 199, 89), radius=16, classic=False)

THEMES = {t.name: t for t in (PARCHMENT, WALNUT, MODERN)}


def current(name: str | None = None) -> Theme:
    """The theme by name, else FRIDAY_THEME, else parchment. An unknown name gets parchment too."""
    raw = name if name is not None else os.environ.get("FRIDAY_THEME", "")
    return THEMES.get(raw.strip().lower(), THEMES[DEFAULT])


def _account_name() -> str:
    try:
        from Foundation import NSFullUserName

        return str(NSFullUserName() or "")
    except Exception:  # off macOS, or without PyObjC
        return ""


def monogram(raw: str | None = None, full_name: str | None = None) -> str:
    """The letters on your seal: FRIDAY_MONOGRAM, else the initials of your Mac account's name
    ("Asha Patil" -> "AP"). At most three letters; Devanagari and other scripts are kept as written."""
    raw = (raw if raw is not None else os.environ.get("FRIDAY_MONOGRAM", "")).strip()
    if raw:
        return raw[:3].upper() if raw.isascii() else raw[:4]
    name = full_name if full_name is not None else _account_name()
    parts = [p for p in name.replace(".", " ").split() if p[:1].isalpha()]
    return "".join(p[0] for p in parts[:2]).upper()


def motto(raw: str | None = None) -> str:
    """The line the panel shows while she's idle. "none" (or "-") for no line."""
    raw = raw if raw is not None else os.environ.get("FRIDAY_MOTTO", "")
    raw = " ".join(raw.split())
    if raw.lower() in {"none", "off", "-"}:
        return ""
    return raw or DEFAULT_MOTTO


def nsfont(theme: Theme, kind: str, size: float, weight: float = 0.0):
    """The AppKit font for `kind` (title, body, italic, type) in this theme; the system font when the
    theme has none or this Mac lacks it. Missing letters (Devanagari...) fall back to a system font."""
    from AppKit import NSFont

    name = {"title": theme.title_font, "body": theme.body_font, "italic": theme.italic_font,
            "type": theme.type_font}.get(kind, "")
    if name:
        font = NSFont.fontWithName_size_(name, size)
        if font is not None:
            return font
    return NSFont.systemFontOfSize_weight_(size, weight)
