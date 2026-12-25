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


def _text(s: str, size: float, color: tuple, weight: float = 0.0, kern: float = 0.0, spacing: float = 2.0):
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
        NSFontAttributeName: NSFont.systemFontOfSize_weight_(size, weight),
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


def _tail_that_fits(text: str, size: float, width: float, max_h: float) -> str:
    """The longest ending of `text`, cut at a word, whose wrapped height fits in max_h."""
    if _measure(_text(text, size, (255, 255, 255)), width)[1] <= max_h:
        return text
    words = text.split()
    lo, hi = 1, len(words)  # number of words dropped from the front
    while lo < hi:
        mid = (lo + hi) // 2
        if _measure(_text("… " + " ".join(words[mid:]), size, (255, 255, 255)), width)[1] <= max_h:
            hi = mid
        else:
            lo = mid + 1
    return "… " + " ".join(words[lo:])


GLASS_TOP, GLASS_BOTTOM = (58, 72, 116, 248), (33, 41, 74, 248)  # Skydive's blue glass, as in the panel
GLASS_EDGE = (255, 255, 255, 88)


def _glass(path) -> None:
    """Fill a path with the blue glass, lighter at the top, and give it a bright edge."""
    from AppKit import NSGradient

    NSGradient.alloc().initWithStartingColor_endingColor_(_rgba(GLASS_BOTTOM), _rgba(GLASS_TOP)) \
        .drawInBezierPath_angle_(path, 90)
    _rgba(GLASS_EDGE).setStroke()
    path.setLineWidth_(1.2)
    path.stroke()


def caption_png(text: str, name: str, width_pt: int, max_lines: int, accent: tuple,
                scale: int = 2) -> tuple[bytes, int, int]:
    """The caption bubble: his name with a coloured dot, then the text, wrapped, the last
    `max_lines` lines kept. Returns (png, width_pt, height_pt)."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    pad, head_h, body = 18, 20, 17.0
    inner = width_pt - 2 * pad
    one_line = _measure(_text("Ag अग्नि", body, (255, 255, 255)), inner)[1]
    text = _tail_that_fits(" ".join(text.split()), body, inner, one_line * max_lines + 2)
    attr = _text(text, body, (255, 255, 255))
    tw, th = _measure(attr, inner)
    title = _text(name.upper(), 11.0, (200, 210, 235, 220), weight=0.3, kern=0.8)
    hw, _ = _measure(title, 1000)
    w_pt = int(max(tw, hw + 14) + 2 * pad)
    h_pt = int(pad + head_h + th + pad - 2)
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(0.5, 0.5, w_pt - 1, h_pt - 1), 20, 20)
        _glass(box)
        _rgba(accent + (255,)).setFill()
        dot_top = pad + 3
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(pad, h_pt - dot_top - 8, 8, 8)).fill()
        _draw(title, pad + 14, pad - 1, hw + 4, 16, h_pt)
        _draw(attr, pad, pad + head_h, inner, th, h_pt)
    return canvas.png(), w_pt, h_pt


def label_png(label: str, ring: int, accent: tuple, scale: int = 2) -> tuple[bytes, int, int, int, int]:
    """The pointer: a ring with a dot, and the label in a box to its right.
    Returns (png, width_pt, height_pt, ring_center_x_pt, ring_center_y_pt) with y from the top."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    pad = 6
    attr = _text(label, 15.0, (255, 255, 255), spacing=0) if label else None
    tw, th = _measure(attr, 600) if attr else (0, 0)
    box_w = tw + 22 if label else 0
    box_h = max(30, th + 10)
    w_pt = int(ring * 2 + pad * 2 + (box_w + 10 if label else 0))
    h_pt = int(max(ring * 2 + pad * 2, box_h + 4))
    cx, cy = ring + pad, h_pt / 2  # cy from the bottom; the same from the top since it's centred
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        for r, width, alpha in ((ring, 4, 255), (ring - 9, 2, 200)):
            _rgba(accent[:3] + (alpha,)).setStroke()
            circle = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
            circle.setLineWidth_(width)
            circle.stroke()
        _rgba(accent[:3] + (255,)).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 4, cy - 4, 8, 8)).fill()
        if label:
            lx = cx + ring + 10
            box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(lx, cy - box_h / 2, box_w, box_h), box_h / 2, box_h / 2)  # a capsule, as in Skydive
            _glass(box)
            _draw(attr, lx + 11, (h_pt - th) / 2, tw + 2, th, h_pt)
    return canvas.png(), w_pt, h_pt, int(cx), int(round(cy))


def halos(image: bytes, points: list[tuple[float, float]], radius: float) -> list[str]:
    """For marks drawn at these points of a screenshot (image pixels), the outline that reads on what's behind
    each: "dark" on a bright area (a white window), "light" on a dark one (review S7). [] if the image can't
    be read here; the marks then get both."""
    try:
        from AppKit import NSBitmapImageRep, NSColorSpace
        from Foundation import NSData

        rep = NSBitmapImageRep.imageRepWithData_(NSData.dataWithBytes_length_(image, len(image)))
        if rep is None:
            return []
        w, h, srgb = rep.pixelsWide(), rep.pixelsHigh(), NSColorSpace.sRGBColorSpace()
        out = []
        for x, y in points:
            levels = []
            for k in range(16):  # around the ring, where the outline goes
                a = 2 * math.pi * k / 16
                px = int(min(max(x + radius * math.cos(a), 0), w - 1))
                py = int(min(max(y + radius * math.sin(a), 0), h - 1))
                c = rep.colorAtX_y_(px, py)
                c = c.colorUsingColorSpace_(srgb) if c is not None else None
                if c is not None:
                    levels.append(0.2126 * c.redComponent() + 0.7152 * c.greenComponent() + 0.0722 * c.blueComponent())
            out.append("" if not levels else "dark" if sum(levels) / len(levels) > 0.55 else "light")
        return out
    except Exception:  # an outline that suits the background is nice to have, never worth failing a step for
        return []


def note_png(text: str, accent: tuple, scale: int = 2) -> tuple[bytes, int, int]:
    """A note that stays on screen (Q15), or the "You have control" chip (Q12): the text in a capsule, in any
    script. Returns (png, width_pt, height_pt)."""
    from Foundation import NSMakeRect

    attr = _text(text, 15.0, (255, 255, 255), spacing=0)
    tw, th = _measure(attr, 520)
    w_pt, h_pt = int(tw + 26), int(max(30, th + 12))
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        from AppKit import NSBezierPath

        box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(1, 1, w_pt - 2, h_pt - 2),
                                                                       min(15, h_pt / 2), min(15, h_pt / 2))
        _glass(box)
        _rgba(accent[:3] + (255,)).setStroke()
        box.setLineWidth_(1.5)
        box.stroke()
        _draw(attr, 13, (h_pt - th) / 2, tw + 2, th, h_pt)
    return canvas.png(), w_pt, h_pt
