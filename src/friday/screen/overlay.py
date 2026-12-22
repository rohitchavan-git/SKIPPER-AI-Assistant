"""Point at something on screen: a ring with a label, for a few seconds.

Runs as its own small process (`python -m friday.screen.overlay x y label
seconds`) so drawing never blocks FRIDAY. On macOS the ring is a
non-activating panel, the kind tooltips use: see-through, always on top,
clicks pass through it, and it never takes focus from the app you (or she)
are typing into (see appkit.py). The picture is drawn with Pillow.
Elsewhere pointing is skipped and she just says where to look.
"""

from __future__ import annotations

import subprocess
import sys

RING = 30  # radius in points
ACCENT = (255, 43, 179, 255)


class Overlay:
    def __init__(self, seconds: float = 3.5) -> None:
        self.seconds = seconds
        self.procs: list[subprocess.Popen] = []

    def point(self, x: float, y: float, label: str = "") -> None:
        argv = [sys.executable, "-m", "friday.screen.overlay", f"{x:.0f}", f"{y:.0f}", label[:80], str(self.seconds)]
        try:
            self.procs.append(subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        except OSError:
            pass

    def clear(self) -> None:
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        self.procs.clear()


class NoOverlay:
    def point(self, x: float, y: float, label: str = "") -> None:
        pass

    def clear(self) -> None:
        pass


def create_overlay(seconds: float = 3.5):
    return Overlay(seconds) if sys.platform == "darwin" else NoOverlay()


def render(label: str, scale: int = 2):
    """The ring and label as a transparent RGBA image, at `scale` pixels per point.
    Returns (image, width_pt, height_pt, ring_center_x_pt, ring_center_y_pt)."""
    from PIL import Image, ImageDraw, ImageFont

    pad = 6
    font = None
    for path in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            font = ImageFont.truetype(path, 15 * scale)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    text_w = (probe.textlength(label, font=font) / scale + 22) if label else 0
    w_pt = int(RING * 2 + pad * 2 + (text_w + 10 if label else 0))
    h_pt = RING * 2 + pad * 2
    img = Image.new("RGBA", (w_pt * scale, h_pt * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = (RING + pad) * scale, (RING + pad) * scale
    for r, width, alpha in ((RING, 4, 255), (RING - 9, 2, 200)):
        rr = r * scale
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=ACCENT[:3] + (alpha,), width=width * scale)
    dot = 4 * scale
    d.ellipse([cx - dot, cy - dot, cx + dot, cy + dot], fill=ACCENT)
    if label:
        lx = cx + (RING + 10) * scale
        box = [lx, cy - 15 * scale, lx + text_w * scale, cy + 15 * scale]
        d.rounded_rectangle(box, radius=8 * scale, fill=(29, 29, 31, 235), outline=ACCENT, width=2 * scale)
        d.text((lx + 11 * scale, cy), label, font=font, fill=(255, 255, 255, 255), anchor="lm")
    return img, w_pt, h_pt, RING + pad, RING + pad


def _show_mac(x: float, y: float, label: str, seconds: float) -> None:  # pragma: no cover - needs a display
    import io

    from .appkit import FloatingPanel

    img, w_pt, h_pt, ox, oy = render(label)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    panel = FloatingPanel()
    panel.show(buf.getvalue(), x - ox, y - oy, w_pt, h_pt)
    panel.pump(seconds)
    panel.hide()


if __name__ == "__main__":  # pragma: no cover
    _x, _y, _label, _secs = sys.argv[1:5]
    if sys.platform == "darwin":
        _show_mac(float(_x), float(_y), _label, float(_secs))
