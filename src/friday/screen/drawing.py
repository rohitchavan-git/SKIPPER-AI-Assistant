"""Text in every script, drawn by macOS itself (AppKit through PyObjC).

Hindi and Marathi (Devanagari), Tamil, Arabic and the rest need two things a plain
font renderer lacks: a font that has the letters, and shaping that joins them
(conjuncts and vowel signs in Devanagari). macOS does both: the system font falls
back to Kohinoor Devanagari and friends, and Core Text shapes the text.

These functions draw the caption bubble and the pointer's label to PNG bytes.
`available()` is False off macOS or without PyObjC; callers then use Pillow.
"""

from __future__ import annotations

import math
import sys

_AVAILABLE: bool | None = None


def available() -> bool:
    global _AVAILABLE
    if _AVAILABLE is None:
        if sys.platform != "darwin":
            _AVAILABLE = False
        else:
            try:
                import AppKit  # noqa: F401
                _AVAILABLE = True
            except ImportError:
                _AVAILABLE = False
    return _AVAILABLE


def _rgba(c: tuple, alpha: float = 1.0):
    from AppKit import NSColor

    a = c[3] / 255 if len(c) > 3 else alpha
    return NSColor.colorWithSRGBRed_green_blue_alpha_(c[0] / 255, c[1] / 255, c[2] / 255, a)


def _text(s: str, size: float, color: tuple, weight: float = 0.0, kern: float = 0.0, spacing: float = 2.0,
          font=None):
    from AppKit import (
        NSFont,
        NSFontAttributeName,
        NSForegroundColorAttributeName,
        NSKernAttributeName,
        NSLineBreakByWordWrapping,
        NSMutableParagraphStyle,
        NSParagraphStyleAttributeName,
    )
    from Foundation import NSAttributedString

    style = NSMutableParagraphStyle.alloc().init()
    style.setLineBreakMode_(NSLineBreakByWordWrapping)
    style.setLineSpacing_(spacing)
    attrs = {
        NSFontAttributeName: font if font is not None else NSFont.systemFontOfSize_weight_(size, weight),
        NSForegroundColorAttributeName: _rgba(color),
        NSParagraphStyleAttributeName: style,
    }
    if kern:
        attrs[NSKernAttributeName] = kern
    return NSAttributedString.alloc().initWithString_attributes_(s, attrs)


def _measure(attr, width: float) -> tuple[float, float]:
    from AppKit import NSStringDrawingUsesFontLeading, NSStringDrawingUsesLineFragmentOrigin
    from Foundation import NSMakeSize

    r = attr.boundingRectWithSize_options_(NSMakeSize(width, 100000),
                                           NSStringDrawingUsesLineFragmentOrigin | NSStringDrawingUsesFontLeading)
    return math.ceil(r.size.width), math.ceil(r.size.height)


def _draw(attr, x: float, top: float, w: float, h: float, canvas_h: float) -> None:
    from AppKit import NSStringDrawingUsesFontLeading, NSStringDrawingUsesLineFragmentOrigin
    from Foundation import NSMakeRect

    attr.drawWithRect_options_(NSMakeRect(x, canvas_h - top - h, w, h),
                               NSStringDrawingUsesLineFragmentOrigin | NSStringDrawingUsesFontLeading)


class _Canvas:
    """A transparent bitmap `w_pt` x `h_pt` points at `scale` pixels per point. Origin bottom left."""

    def __init__(self, w_pt: float, h_pt: float, scale: int) -> None:
        from AppKit import NSBitmapImageRep, NSDeviceRGBColorSpace, NSGraphicsContext
        from Foundation import NSMakeSize

        self.rep = NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(  # noqa: E501
            None, int(w_pt * scale), int(h_pt * scale), 8, 4, True, False, NSDeviceRGBColorSpace, 0, 0)
        self.rep.setSize_(NSMakeSize(w_pt, h_pt))
        self.ctx = NSGraphicsContext.graphicsContextWithBitmapImageRep_(self.rep)

    def __enter__(self) -> "_Canvas":
        from AppKit import NSGraphicsContext

        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.setCurrentContext_(self.ctx)
        return self

    def __exit__(self, *exc) -> None:
        from AppKit import NSGraphicsContext

        self.ctx.flushGraphics()
        NSGraphicsContext.restoreGraphicsState()

    def png(self) -> bytes:
        from AppKit import NSPNGFileType

        return bytes(self.rep.representationUsingType_properties_(NSPNGFileType, {}))


def _tail_that_fits(text: str, size: float, width: float, max_h: float, font=None) -> str:
    """The longest ending of `text`, cut at a word, whose wrapped height fits in max_h."""
    if _measure(_text(text, size, (255, 255, 255), font=font), width)[1] <= max_h:
        return text
    words = text.split()
    lo, hi = 1, len(words)  # number of words dropped from the front
    while lo < hi:
        mid = (lo + hi) // 2
        if _measure(_text("… " + " ".join(words[mid:]), size, (255, 255, 255), font=font), width)[1] <= max_h:
            hi = mid
        else:
            lo = mid + 1
    return "… " + " ".join(words[lo:])


def _frame(w_pt: float, h_pt: float, t) -> None:
    """The vintage double frame: a brass line, a hairline inside it, diamonds at the corners."""
    from AppKit import NSBezierPath
    from Foundation import NSMakePoint, NSMakeRect

    outer = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(3.5, 3.5, w_pt - 7, h_pt - 7),
                                                                    max(t.radius - 2, 1), max(t.radius - 2, 1))
    _rgba(t.frame + (255,)).setStroke()
    outer.setLineWidth_(1.25)
    outer.stroke()
    inner = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(6.5, 6.5, w_pt - 13, h_pt - 13), 1, 1)
    _rgba(t.frame + (140,)).setStroke()
    inner.setLineWidth_(0.5)
    inner.stroke()
    _rgba(t.frame + (255,)).setFill()
    for cx, cy in ((6.5, 6.5), (w_pt - 6.5, 6.5), (6.5, h_pt - 6.5), (w_pt - 6.5, h_pt - 6.5)):
        d = NSBezierPath.bezierPath()
        d.moveToPoint_(NSMakePoint(cx, cy - 3))
        d.lineToPoint_(NSMakePoint(cx + 3, cy))
        d.lineToPoint_(NSMakePoint(cx, cy + 3))
        d.lineToPoint_(NSMakePoint(cx - 3, cy))
        d.closePath()
        d.fill()


def _seal(cx: float, cy: float, r: float, mono: str, t) -> None:
    """A wax seal with the monogram pressed into it (cy from the bottom)."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    from ..theme import nsfont

    _rgba(t.seal + (255,)).setFill()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r)).fill()
    ring = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r + 2.5, cy - r + 2.5, 2 * r - 5, 2 * r - 5))
    _rgba(t.seal_ink + (128,)).setStroke()
    ring.setLineWidth_(0.75)
    ring.stroke()
    if mono:
        size = {1: r * 1.0, 2: r * 0.8}.get(len(mono), r * 0.62)
        attr = _text(mono, size, t.seal_ink + (255,), spacing=0, font=nsfont(t, "title", size))
        w, h = _measure(attr, 200)
        attr.drawWithRect_options_(NSMakeRect(cx - w / 2, cy - h / 2 + 0.5, w + 1, h), 1)


def caption_png(text: str, name: str, width_pt: int, max_lines: int, accent: tuple = (),
                scale: int = 2, look=None) -> tuple[bytes, int, int]:
    """The caption bubble: her name (with a dot, or in the vintage looks a seal with your monogram),
    then the text, wrapped, the last `max_lines` lines kept. Colours and type from the theme
    (theme.py; `accent`, if given, colours the modern dot). Returns (png, width_pt, height_pt)."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    from .. import theme as looks

    t = look or looks.current()
    classic = t.classic
    pad, body = (24, 18.0) if classic else (18, 17.0)
    head_h = 38 if classic else 20
    body_font = looks.nsfont(t, "body", body) if classic else None
    inner = width_pt - 2 * pad
    one_line = _measure(_text("Ag अग्नि", body, (255, 255, 255), font=body_font), inner)[1]
    text = _tail_that_fits(" ".join(text.split()), body, inner, one_line * max_lines + 2, font=body_font)
    attr = _text(text, body, t.ink + (255,), font=body_font)
    tw, th = _measure(attr, inner)
    if classic:
        title = _text(name.upper(), 12.0, t.ink + (255,), kern=3.0, font=looks.nsfont(t, "title", 12.0))
    else:
        title = _text(name.upper(), 11.0, (235, 235, 240, 200), weight=0.3, kern=0.8)
    hw, _ = _measure(title, 1000)
    lead = 30 if classic else 14  # what comes before the name: the seal, or the dot
    w_pt = int(max(tw, hw + lead) + 2 * pad)
    h_pt = int(pad + head_h + th + pad - 2)
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(0.5, 0.5, w_pt - 1, h_pt - 1),
                                                                      t.radius, t.radius)
        _rgba(t.paper + (int(255 * t.paper_alpha),)).setFill()
        box.fill()
        if classic:
            _frame(w_pt, h_pt, t)
            _seal(pad + 10, h_pt - pad - 7, 10, looks.monogram(), t)
            _draw(title, pad + lead, pad - 1, hw + 4, 18, h_pt)
            rule_top = pad + head_h - 12  # a hairline under the name
            _rgba(t.frame + (150,)).setFill()
            NSBezierPath.fillRect_(NSMakeRect(pad, h_pt - rule_top, min(w_pt - 2 * pad, hw + lead + 24), 0.75))
        else:
            _rgba(t.frame + (int(255 * t.frame_alpha * 2),)).setStroke()
            box.setLineWidth_(1)
            box.stroke()
            _rgba(tuple(accent[:3] or t.accent) + (255,)).setFill()
            dot_top = pad + 3
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(pad, h_pt - dot_top - 8, 8, 8)).fill()
            _draw(title, pad + 14, pad - 1, hw + 4, 16, h_pt)
        _draw(attr, pad, pad + head_h, inner, th, h_pt)
    return canvas.png(), w_pt, h_pt


def label_png(label: str, ring: int, accent: tuple = (), scale: int = 2,
              look=None) -> tuple[bytes, int, int, int, int]:
    """The pointer: a ring with a dot, and the label in a box to its right. In the vintage looks the
    ring sits on a paper-coloured halo (so it shows on dark windows too) and the label is a little
    paper card. Returns (png, width_pt, height_pt, ring_center_x_pt, ring_center_y_pt), y from the top."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    from .. import theme as looks

    t = look or looks.current()
    accent = tuple(accent[:3]) if (accent and not t.classic) else t.accent
    pad = 6
    font = looks.nsfont(t, "body", 16.0) if t.classic else None
    ink = t.ink if t.classic else (255, 255, 255)
    attr = _text(label, 16.0 if t.classic else 15.0, ink, spacing=0, font=font) if label else None
    tw, th = _measure(attr, 600) if attr else (0, 0)
    box_w = tw + 22 if label else 0
    box_h = max(30, th + 10)
    w_pt = int(ring * 2 + pad * 2 + (box_w + 10 if label else 0))
    h_pt = int(max(ring * 2 + pad * 2, box_h + 4))
    cx, cy = ring + pad, h_pt / 2  # cy from the bottom; the same from the top since it's centred
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        if t.classic:  # the halo under the rings
            for r, width in ((ring, 7), (ring - 9, 4.5)):
                _rgba(t.paper + (200,)).setStroke()
                halo = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
                halo.setLineWidth_(width)
                halo.stroke()
        for r, width, alpha in ((ring, 4, 255), (ring - 9, 2, 200)):
            _rgba(accent[:3] + (alpha,)).setStroke()
            circle = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
            circle.setLineWidth_(width)
            circle.stroke()
        _rgba(accent[:3] + (255,)).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 4, cy - 4, 8, 8)).fill()
        if label:
            lx = cx + ring + 10
            radius = 3 if t.classic else 8
            box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(lx, cy - box_h / 2, box_w, box_h), radius, radius)
            _rgba(t.paper + (245,) if t.classic else (29, 29, 31, 235)).setFill()
            box.fill()
            _rgba((t.frame if t.classic else accent[:3]) + (255,)).setStroke()
            box.setLineWidth_(1.5 if t.classic else 2)
            box.stroke()
            _draw(attr, lx + 11, (h_pt - th) / 2, tw + 2, th, h_pt)
    return canvas.png(), w_pt, h_pt, int(cx), int(round(cy))
