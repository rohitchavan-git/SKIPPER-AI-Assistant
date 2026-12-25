"""Numbered steps on screen, with arrows between them, that follow you as you click them (guide mode).

He shows the steps you can take on the screen as it is now: a ring on each control, its number, a short
instruction next to it, and an arrow to the next one. Click step 1 and it turns into a tick, and step 2
lights up. Once you have clicked them all, he looks again and shows what comes next (the menu that opened,
the next window).

Runs as its own process, like the pointer (overlay.py):

    python -m skipper.screen.guide            first line of stdin: {"steps": [{"x", "y", "label", "n"}], "timeout"}

It prints "clicked N" for each step you follow, then "done" (all followed) or "timeout", and quits.
Closing its stdin, or ending the process, takes the steps away. It sees your clicks through a global
mouse monitor, which needs no permission (only watching keys does); it never sees what you type.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass

RING = 30  # as the pointer's ring (overlay.py)
HIT = 48  # a click this close to a step's centre follows it (most buttons are smaller than 96 points)
ACCENT = (88, 150, 255)  # Skydive blue
DONE = (52, 199, 89)  # macOS green
TIMEOUT_S = 120.0


@dataclass
class GuideStep:
    x: float  # screen points from the top left of the main display, like screenshots
    y: float
    label: str = ""
    n: int = 1  # the number shown
    halo: str = ""  # the outline that reads on what's behind: "dark", "light", or "" for both (drawing.halos)


def parse(line: str) -> tuple[list[GuideStep], float, tuple[float, float, float, float] | None]:
    """The steps (in points from the area's top left), how long to wait, and the area: the display they are
    on, (x, y, w, h) in global points, or None for the main display."""
    spec = json.loads(line)
    area = spec.get("area")
    area = tuple(float(v) for v in area) if isinstance(area, list) and len(area) == 4 else None
    ox, oy = (area[0], area[1]) if area else (0.0, 0.0)
    steps = [GuideStep(float(s["x"]) - ox, float(s["y"]) - oy, str(s.get("label") or "")[:80],
                       int(s.get("n") or i + 1), str(s.get("halo") or "") if s.get("halo") in {"dark", "light"} else "")
             for i, s in enumerate(spec.get("steps") or [])]
    return steps, float(spec.get("timeout") or TIMEOUT_S), area  # type: ignore[return-value]


class Progress:
    """Which steps you have followed. A click on a later step counts the ones before it too (you knew)."""

    def __init__(self, steps: list[GuideStep], hit: float = HIT) -> None:
        self.steps, self.hit = steps, hit
        self.followed = 0

    @property
    def finished(self) -> bool:
        return self.followed >= len(self.steps)

    def click(self, x: float, y: float) -> list[int]:
        """You clicked at (x, y): the numbers of the steps that this follows (none if it missed them)."""
        best = None
        for i in range(self.followed, len(self.steps)):
            d = math.hypot(x - self.steps[i].x, y - self.steps[i].y)
            if d <= self.hit and (best is None or d < best[1]):
                best = (i, d)
        if best is None:
            return []
        newly = [s.n for s in self.steps[self.followed:best[0] + 1]]
        self.followed = best[0] + 1
        return newly


def label_left(x: float, box_w: float, screen_w: float, ring: float = RING) -> bool:
    """The instruction goes to the right of the ring, unless it would run off the screen."""
    return x + ring + 10 + box_w > screen_w - 8 and x - ring - 10 - box_w >= 8


def arrow(a: GuideStep, b: GuideStep, ring: float = RING) -> tuple[tuple[float, float], ...] | None:
    """A gentle curve from ring a to ring b: (start, control, end), each (x, y) from the top left.
    None when the rings touch (no room for an arrow)."""
    dx, dy = b.x - a.x, b.y - a.y
    dist = math.hypot(dx, dy)
    if dist <= 2 * ring + 16:
        return None
    ux, uy = dx / dist, dy / dist
    start = (a.x + ux * (ring + 4), a.y + uy * (ring + 4))
    end = (b.x - ux * (ring + 8), b.y - uy * (ring + 8))
    bend = min(60.0, dist * 0.18)
    mid = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    control = (mid[0] - uy * bend, mid[1] + ux * bend)  # bends to the left of the direction of travel
    return start, control, end


_CORNERS = ((-0.72, -0.72), (0.72, -0.72), (-0.72, 0.72), (0.72, 0.72))  # top left first, y down


def badge_corner(steps: list[GuideStep], i: int) -> tuple[float, float]:
    """Where step i's number sits on its ring, as a fraction of the ring (x right, y down): the top left,
    unless an arrow arrives or leaves there."""
    ways = []
    for j in (i - 1, i + 1):
        if 0 <= j < len(steps):
            dx, dy = steps[j].x - steps[i].x, steps[j].y - steps[i].y
            d = math.hypot(dx, dy)
            if d:
                ways.append((dx / d, dy / d))
    if not ways:
        return _CORNERS[0]
    return min(_CORNERS, key=lambda c: (round(max((c[0] * u + c[1] * v) / 1.018 for u, v in ways), 2),
                                        _CORNERS.index(c)))


# ---- drawing (macOS) ------------------------------------------------------------------------------------

def render_png(steps: list[GuideStep], followed: int, screen_w: float, screen_h: float,
               scale: int = 2) -> bytes:  # pragma: no cover - needs AppKit
    """The whole picture, as big as the screen: arrows, then rings, numbers and instructions."""
    from AppKit import NSBezierPath
    from Foundation import NSMakePoint, NSMakeRect

    from .drawing import _Canvas, _draw, _glass, _measure, _rgba, _text

    H = screen_h

    def pt(p):  # top-left points to the canvas, which counts from the bottom
        return NSMakePoint(p[0], H - p[1])

    def outline(path, width: float, halo: str) -> None:
        """A thin dark and/or light edge under a mark, so it reads on a white window and on a dark one."""
        for kind, color, extra in (("dark", (0, 0, 0, 110), 5.0), ("light", (255, 255, 255, 170), 2.5)):
            if halo in ("", kind):
                path.setLineWidth_(width + (extra if halo == "" else 3.5))
                _rgba(color).setStroke()
                path.stroke()
        path.setLineWidth_(width)

    canvas = _Canvas(screen_w, screen_h, scale)
    with canvas:
        for i in range(len(steps) - 1):
            path = arrow(steps[i], steps[i + 1])
            if path is None:
                continue
            start, control, end = path
            done = i + 1 < followed
            color = DONE if done else ACCENT
            line = NSBezierPath.bezierPath()
            line.moveToPoint_(pt(start))
            line.curveToPoint_controlPoint1_controlPoint2_(pt(end), pt(control), pt(control))
            line.setLineWidth_(3.5)
            line.setLineCapStyle_(1)
            if i >= followed:  # the way ahead: dashed
                line.setLineDash_count_phase_([9.0, 7.0], 2, 0.0)
            outline(line, 3.5, steps[i + 1].halo)
            _rgba(color + (230,)).setStroke()
            line.stroke()
            # the head, along the curve's last stretch
            hx, hy = end[0] - control[0], end[1] - control[1]
            hl = math.hypot(hx, hy) or 1.0
            hx, hy = hx / hl, hy / hl
            tip = (end[0] + hx * 6, end[1] + hy * 6)
            left = (end[0] - hx * 10 - hy * 8, end[1] - hy * 10 + hx * 8)
            right = (end[0] - hx * 10 + hy * 8, end[1] - hy * 10 - hx * 8)
            head = NSBezierPath.bezierPath()
            head.moveToPoint_(pt(tip))
            head.lineToPoint_(pt(left))
            head.lineToPoint_(pt(right))
            head.closePath()
            _rgba(color + (240,)).setFill()
            head.fill()
        for i, s in enumerate(steps):
            done, now = i < followed, i == followed
            cx, cy = s.x, H - s.y
            if done:
                _rgba(DONE + (235,)).setFill()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 14, cy - 14, 28, 28)).fill()
                tick = NSBezierPath.bezierPath()
                tick.moveToPoint_(NSMakePoint(cx - 6, cy))
                tick.lineToPoint_(NSMakePoint(cx - 1.5, cy - 5))
                tick.lineToPoint_(NSMakePoint(cx + 7, cy + 5))
                tick.setLineWidth_(3)
                tick.setLineCapStyle_(1)
                tick.setLineJoinStyle_(1)
                _rgba((255, 255, 255, 255)).setStroke()
                tick.stroke()
                continue
            alpha = 255 if now else 190
            # the step to take now: two solid rings; steps still to come: one dashed ring, so they differ in
            # shape, not only in a lighter colour (review S7)
            rings = ((RING, 4, alpha), (RING - 9, 2, int(alpha * 0.8))) if now else ((RING, 3, alpha),)
            for r, width, a in rings:
                circle = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
                if not now:
                    circle.setLineDash_count_phase_([7.0, 5.0], 2, 0.0)
                outline(circle, width, s.halo)
                _rgba(ACCENT + (a,)).setStroke()
                circle.stroke()
            _rgba(ACCENT + (alpha,)).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - 4, cy - 4, 8, 8)).fill()
            # the number, on a corner of the ring that no arrow touches
            fx, fy = badge_corner(steps, i)
            bx, by, br = cx + RING * fx, cy - RING * fy, 12
            _rgba(ACCENT + (255 if now else 200,)).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(bx - br, by - br, 2 * br, 2 * br)).fill()
            num = _text(str(s.n), 13.0, (255, 255, 255), weight=0.4, spacing=0)
            nw, nh = _measure(num, 100)
            _draw(num, bx - nw / 2, H - by - nh / 2, nw + 2, nh, H)
            if s.label:
                attr = _text(s.label, 15.0 if now else 14.0, (255, 255, 255, 255 if now else 190), spacing=0)
                tw, th = _measure(attr, 420)
                box_w, box_h = tw + 22, max(30, th + 10)
                lx = cx - RING - 10 - box_w if label_left(cx, box_w, screen_w) else cx + RING + 10
                lx = max(8.0, min(lx, screen_w - 8 - box_w))
                ly = max(8.0, min(cy - box_h / 2, H - 8 - box_h))
                box = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(  # a glass capsule, as in Skydive
                    NSMakeRect(lx, ly, box_w, box_h), box_h / 2, box_h / 2)
                outline(box, 0.5, s.halo)
                if now:
                    _glass(box)
                else:  # steps still to come: fainter
                    _rgba((33, 41, 74, 215)).setFill()
                    box.fill()
                _draw(attr, lx + 11, H - (ly + box_h / 2) - th / 2, tw + 2, th, H)
    return canvas.png()


def make_panel(where):
    """The see-through panel the steps are drawn on: on top, click-through, and left out of
    screenshots, so when he looks again he sees your screen, not his own steps."""
    from AppKit import NSColor, NSPanel

    from .appkit import SHARING_NONE

    panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(where, 1 << 7, 2, False)
    panel.setOpaque_(False)
    panel.setBackgroundColor_(NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setIgnoresMouseEvents_(True)  # your clicks go to your apps
    panel.setSharingType_(SHARING_NONE)
    panel.setLevel_(101)
    panel.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
    return panel


def main() -> None:  # pragma: no cover - needs a display
    import threading

    from AppKit import (
        NSApplication,
        NSData,
        NSEvent,
        NSImage,
        NSImageView,
        NSScreen,
    )
    from Foundation import NSMakeRect, NSMakeSize
    from PyObjCTools import AppHelper

    steps, timeout, area = parse(sys.stdin.readline())
    if not steps:
        print("done", flush=True)
        return
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(1)  # accessory: no Dock icon, never takes focus
    main_h = NSScreen.screens()[0].frame().size.height  # Cocoa counts up from the main display's bottom
    X, Y, W, H = area or (0.0, 0.0, NSScreen.screens()[0].frame().size.width, main_h)  # the display he saw
    where = NSMakeRect(X, main_h - Y - H, W, H)
    panel = make_panel(where)
    view = NSImageView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
    panel.setContentView_(view)
    progress = Progress(steps)

    def redraw() -> None:
        png = render_png(steps, progress.followed, W, H)
        image = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(png, len(png)))
        image.setSize_(NSMakeSize(W, H))
        view.setImage_(image)

    def finish(word: str) -> None:
        print(word, flush=True)
        AppHelper.callLater(0.25, AppHelper.stopEventLoop)

    def clicked(event) -> None:
        loc = NSEvent.mouseLocation()  # global, from the main display's bottom left
        newly = progress.click(loc.x - X, (main_h - loc.y) - Y)
        for n in newly:
            print(f"clicked {n}", flush=True)
        if newly:
            redraw()
            if progress.finished:
                finish("done")

    def watch_stdin() -> None:  # SKIPPER closes it to take the steps away
        for _ in sys.stdin:
            pass
        AppHelper.callAfter(AppHelper.stopEventLoop)

    redraw()
    panel.setFrame_display_(where, True)
    panel.orderFrontRegardless()
    monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(1 << 1, clicked)  # left mouse down
    threading.Thread(target=watch_stdin, daemon=True).start()
    AppHelper.callLater(timeout, lambda: finish("timeout"))
    AppHelper.runEventLoop(installInterrupt=True)
    if monitor is not None:
        NSEvent.removeMonitor_(monitor)


if __name__ == "__main__":  # pragma: no cover
    main()
