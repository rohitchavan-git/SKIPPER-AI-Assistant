"""The question at the button (Q11): a ring on the real control, and a card beside it that says what will
happen, with buttons named for the action ("Send" and "Not now").

Runs as its own process, like the pointer and the guide (overlay.py, guide.py):

    python -m skipper.screen.card     first line of stdin: {"frame", "x", "y", "title", "lines", "yes", "no",
                                      "strong", "buttons", "area", "timeout"}

It prints "yes" or "no" when you click one of its buttons, or "timeout", and quits. Closing its stdin (he
got your answer another way: the panel, your voice) takes it away. The ring lets clicks through to your app;
the card takes its own clicks without taking focus from the app he is using, and both are left out of
screenshots. The question is in the panel too, so a control he can't place on screen still gets asked.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field

ACCENT = (88, 150, 255)  # Skydive blue, as the pointer and the guide
STRONG = (255, 105, 97)  # for money and what can't be taken back: the Yes button and the ring
RING_PAD = 5  # points between the control and its ring
POINT_RING = 22  # half the ring's size when only the click point is known
CARD_W = 340
GAP = 12  # between the ring and the card
MARGIN = 8  # from the edge of the display
PAD = 16
BUTTON_H = 30
TIMEOUT_S = 125.0  # a little longer than the panel waits (ASK_TIMEOUT_S): the panel's timeout answers no


@dataclass
class CardSpec:
    title: str
    lines: list[str] = field(default_factory=list)
    yes: str = "Yes"
    no: str = "No"
    frame: tuple[float, float, float, float] | None = None  # the control: x, y, w, h, from the top left
    x: float = 0.0  # where he would click, when the control's outline isn't known
    y: float = 0.0
    strong: bool = False  # money, or what can't be taken back
    buttons: bool = True  # False when the answer comes from somewhere else (a terminal)
    area: tuple[float, float, float, float] | None = None  # the display, x, y, w, h
    timeout: float = TIMEOUT_S


def parse(line: str) -> CardSpec | None:
    try:
        d = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or not d.get("title"):
        return None

    def box(v):
        return tuple(float(n) for n in v) if isinstance(v, (list, tuple)) and len(v) == 4 else None

    return CardSpec(str(d["title"]), [str(s) for s in d.get("lines") or [] if s], str(d.get("yes") or "Yes")[:28],
                    str(d.get("no") or "No")[:28], box(d.get("frame")), float(d.get("x") or 0),
                    float(d.get("y") or 0), bool(d.get("strong")), d.get("buttons", True) is not False,
                    box(d.get("area")), float(d.get("timeout") or TIMEOUT_S))


def ring_rect(spec: CardSpec) -> tuple[float, float, float, float]:
    """The ring around the control (its real outline, a little bigger), or a square around the click point."""
    if spec.frame and spec.frame[2] > 0 and spec.frame[3] > 0:
        x, y, w, h = spec.frame
        w, h = max(w, 16), max(h, 16)
        return x - RING_PAD, y - RING_PAD, w + 2 * RING_PAD, h + 2 * RING_PAD
    return spec.x - POINT_RING, spec.y - POINT_RING, 2 * POINT_RING, 2 * POINT_RING


def place(ring: tuple[float, float, float, float], w: float, h: float,
          area: tuple[float, float, float, float] | None) -> tuple[float, float]:
    """Where the card goes (top left): to the right of the ring, else the left, else below, else above, and
    always on the display."""
    ax, ay, aw, ah = area or (0.0, 0.0, 1e6, 1e6)
    rx, ry, rw, rh = ring
    top = min(max(ry + rh / 2 - h / 2, ay + MARGIN), ay + ah - h - MARGIN)
    left = min(max(rx + rw / 2 - w / 2, ax + MARGIN), ax + aw - w - MARGIN)
    if rx + rw + GAP + w <= ax + aw - MARGIN:
        return rx + rw + GAP, top
    if rx - GAP - w >= ax + MARGIN:
        return rx - GAP - w, top
    if ry + rh + GAP + h <= ay + ah - MARGIN:
        return left, ry + rh + GAP
    return left, max(ry - GAP - h, ay + MARGIN)


def hit(rects: dict[str, tuple[float, float, float, float]], x: float, y: float) -> str | None:
    """Which button (yes or no) a click at (x, y) on the card, from its top left, is on."""
    for name, (bx, by, bw, bh) in rects.items():
        if bx <= x <= bx + bw and by <= y <= by + bh:
            return name
    return None


def card_png(spec: CardSpec, scale: int = 2):  # pragma: no cover - needs AppKit
    """The card: the question in bold, the notes under it, and the buttons at the bottom right. Returns
    (png, width_pt, height_pt, {"yes": rect, "no": rect}) with rects from the top left, in points."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    from .drawing import _Canvas, _draw, _glass, _measure, _rgba, _text

    inner = CARD_W - 2 * PAD
    title = _text(spec.title, 15.0, (255, 255, 255), weight=0.3)
    tw, th = _measure(title, inner)
    notes = [_text(s, 13.0, (214, 222, 240)) for s in spec.lines]
    sizes = [_measure(n, inner) for n in notes]
    labels = [_text(spec.no, 14.0, (255, 255, 255), weight=0.2, spacing=0),
              _text(spec.yes, 14.0, (255, 255, 255), weight=0.4, spacing=0)]
    widths = [max(_measure(a, 400)[0] + 28, 76) for a in labels]
    body = th + sum(h + 6 for _, h in sizes)
    h_pt = int(PAD + body + (14 + BUTTON_H if spec.buttons else 0) + PAD)
    w_pt = CARD_W
    rects: dict[str, tuple[float, float, float, float]] = {}
    canvas = _Canvas(w_pt, h_pt, scale)
    with canvas:
        box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(0.5, 0.5, w_pt - 1, h_pt - 1), 16, 16)
        _glass(box)
        edge = STRONG if spec.strong else ACCENT
        _rgba(edge + (230,)).setStroke()
        box.setLineWidth_(2.0)
        box.stroke()
        top = PAD
        _draw(title, PAD, top, inner, th, h_pt)
        top += th
        for n, (_, nh) in zip(notes, sizes):
            top += 6
            _draw(n, PAD, top, inner, nh, h_pt)
            top += nh
        if spec.buttons:
            by = h_pt - PAD - BUTTON_H
            bx = w_pt - PAD - widths[0] - 10 - widths[1]
            for name, label, w, fill in (("no", labels[0], widths[0], (255, 255, 255, 40)),
                                         ("yes", labels[1], widths[1], (STRONG if spec.strong else ACCENT) + (255,))):
                rects[name] = (bx, by, w, BUTTON_H)
                pill = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                    NSMakeRect(bx, h_pt - by - BUTTON_H, w, BUTTON_H), BUTTON_H / 2, BUTTON_H / 2)
                _rgba(fill).setFill()
                pill.fill()
                lw, lh = _measure(label, 400)
                _draw(label, bx + (w - lw) / 2, by + (BUTTON_H - lh) / 2, lw + 2, lh, h_pt)
                bx += w + 10
    return canvas.png(), w_pt, h_pt, rects


def ring_png(w: float, h: float, strong: bool, scale: int = 2) -> bytes:  # pragma: no cover - needs AppKit
    """A rounded outline that fits the control, in two tones so it reads on light and dark windows."""
    from AppKit import NSBezierPath
    from Foundation import NSMakeRect

    from .drawing import _Canvas, _rgba

    canvas = _Canvas(w, h, scale)
    radius = min(10.0, h / 2, w / 2)
    with canvas:
        for inset, width, color in ((1.5, 3.0, (255, 255, 255, 200)), (2.5, 2.5, (STRONG if strong else ACCENT) + (255,))):
            path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(inset, inset, w - 2 * inset, h - 2 * inset), radius, radius)
            path.setLineWidth_(width)
            _rgba(color).setStroke()
            path.stroke()
    return canvas.png()


def main() -> None:  # pragma: no cover - needs a display
    import threading

    from AppKit import NSApplication, NSColor, NSData, NSImage, NSImageView, NSPanel, NSScreen
    from Foundation import NSMakeRect, NSMakeSize
    from PyObjCTools import AppHelper

    from .appkit import SHARING_NONE

    spec = parse(sys.stdin.readline())
    if spec is None:
        return
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # accessory: no Dock icon, never takes focus
    main_h = NSScreen.screens()[0].frame().size.height  # Cocoa counts up from the main display's bottom
    answered = []

    def finish(word: str) -> None:
        if not answered:
            answered.append(word)
            print(word, flush=True)
            AppHelper.callLater(0.05, AppHelper.stopEventLoop)

    def panel_at(x, y, w, h, clicks: bool):
        where = NSMakeRect(x, main_h - y - h, w, h)
        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(where, 1 << 7, 2, False)  # non-activating
        panel.setOpaque_(False)
        panel.setBackgroundColor_(NSColor.clearColor())
        panel.setHasShadow_(clicks)
        panel.setIgnoresMouseEvents_(not clicks)  # the ring lets your clicks through; the card takes its own
        panel.setBecomesKeyOnlyIfNeeded_(True)  # a click on a button never takes the keyboard from your app
        panel.setSharingType_(SHARING_NONE)  # not in screenshots: he never takes his own card for the app's
        panel.setLevel_(101)
        panel.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
        return panel, where

    def image(png, w, h):
        img = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(png, len(png)))
        img.setSize_(NSMakeSize(w, h))
        return img

    png, w, h, rects = card_png(spec)

    class CardView(NSImageView):
        def acceptsFirstMouse_(self, event):
            return True  # the first click is a button press, not a click to bring the card forward

        def mouseDown_(self, event):
            p = self.convertPoint_fromView_(event.locationInWindow(), None)
            which = hit(rects, p.x, h - p.y)
            if which:
                finish(which)

    rx, ry, rw, rh = ring_rect(spec)
    ring_panel, ring_where = panel_at(rx, ry, rw, rh, False)
    ring_view = NSImageView.alloc().initWithFrame_(NSMakeRect(0, 0, rw, rh))
    ring_view.setImage_(image(ring_png(rw, rh, spec.strong), rw, rh))
    ring_panel.setContentView_(ring_view)
    cx, cy = place((rx, ry, rw, rh), w, h, spec.area)
    card_panel, card_where = panel_at(cx, cy, w, h, spec.buttons)
    view = CardView.alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
    view.setImage_(image(png, w, h))
    card_panel.setContentView_(view)
    for panel, where in ((ring_panel, ring_where), (card_panel, card_where)):
        panel.setFrame_display_(where, True)
        panel.orderFrontRegardless()

    def watch_stdin() -> None:  # SKIPPER closes it when you answered in the panel or by voice
        for _ in sys.stdin:
            pass
        AppHelper.callAfter(AppHelper.stopEventLoop)

    threading.Thread(target=watch_stdin, daemon=True).start()
    AppHelper.callLater(spec.timeout, lambda: finish("timeout"))
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":  # pragma: no cover
    main()
