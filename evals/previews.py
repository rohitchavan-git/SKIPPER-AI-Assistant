"""Pictures of SKIPPER's panel, captions, pointer and guide steps, drawn by his own code off screen
(nothing appears on your display). macOS only.

    python -m evals.previews <folder>

Used by the review packet (evals/packet.py) and handy when changing how he looks.
"""

from __future__ import annotations

import sys
from pathlib import Path

def _save_view(view, path: Path) -> None:
    from AppKit import NSPNGFileType

    rep = view.bitmapImageRepForCachingDisplayInRect_(view.bounds())
    view.cacheDisplayInRect_toBitmapImageRep_(view.bounds(), rep)
    path.write_bytes(bytes(rep.representationUsingType_properties_(NSPNGFileType, {})))


def draw(out: Path) -> list[Path]:
    """Draw every picture into `out`; returns the files written."""
    from AppKit import NSApplication

    NSApplication.sharedApplication()
    from skipper.app import ui
    from skipper.screen import caption, drawing, overlay
    from skipper.screen.guide import GuideStep, render_png

    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    panel = ui.PanelUI.alloc().init()
    panel.tint.on_glass = False  # the Mac's glass shows only on a real screen: these are the solid look
    panel.set_state("idle")
    written.append(out / "panel-start.png")  # nothing said yet: just the bar with the orb
    _save_view(panel.panel.contentView(), written[-1])
    panel.set_state("listening")
    panel.hearing("put the order total in a new note")
    panel.orb.orb.hear(0.7)
    for _ in range(12):
        panel.orb.orb.step(1 / 30)
    written.append(out / "panel-listening.png")
    _save_view(panel.panel.contentView(), written[-1])
    panel.set_state("thinking")
    panel.you("put the order total in a new note")
    panel.her("Order #1042 comes to ₹2,345, Boss.")
    panel.her("I've written it in a new note called Order total.")
    panel.note("open_app Notes")
    panel.note('type "Order #1042 total: ₹2,345"')
    panel.set_state("idle")
    for state, suffix in (("idle", ""), ("acting", "-working"), ("asking", "-asking")):
        if state == "asking":  # (not panel.ask: that brings the panel up on screen)
            panel.you("buy the blue mug")
            panel.her("Place the order for the blue mug for ₹499?")
        panel.set_state(state)
        for _ in range(40):  # the orb gets there over time
            panel.orb.orb.step(1 / 30)
        path = out / f"panel{suffix}.png"
        _save_view(panel.panel.contentView(), path)
        written.append(path)
    png, _, _ = drawing.caption_png("बॉस, पाच मिनिटांचा टाइमर लावतो. Your table for two in Pune is reserved "
                                    "for 8 pm.", "Skipper", 600, 5, caption.ACCENT)
    written.append(out / "caption.png")
    written[-1].write_bytes(png)
    label, *_ = drawing.label_png("Click Reserve a table", 30, overlay.ACCENT)
    written.append(out / "pointer.png")
    written[-1].write_bytes(label)
    steps = [GuideStep(110, 150, "Click File", 1), GuideStep(430, 160, "Choose Export…", 2)]
    written.append(out / "guide.png")
    written[-1].write_bytes(render_png(steps, 0, 700, 300))
    panel.status_item.statusBar().removeStatusItem_(panel.status_item)  # the menu bar icon it made
    return written


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m evals.previews <folder>")
    for p in draw(Path(sys.argv[1])):
        print(p.name)
