"""Point at something on screen: a ring with a label, for a few seconds.

Runs as its own small process (`python -m friday.screen.overlay x y label
seconds`) so drawing never blocks FRIDAY. On macOS the ring is a
non-activating panel, the kind tooltips use: see-through, always on top,
clicks pass through it, and it never takes focus from the app you (or she)
are typing into (see appkit.py). The picture is drawn with Pillow.
Elsewhere pointing is skipped and she just says where to look.
"""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from typing import Callable

RING = 30  # radius in points
ACCENT = (88, 150, 255, 255)  # Skydive blue


class Overlay:
    def __init__(self, seconds: float = 3.5) -> None:
        self.seconds = seconds
        self.procs: list[subprocess.Popen] = []

    def point(self, x: float, y: float, label: str = "") -> None:
        self._show(x, y, label[:80], self.seconds)

    def flash(self, x: float, y: float) -> None:
        """A quick ring where she pressed something without moving your pointer. Screenshots don't show it."""
        self._show(x, y, "", 0.8, "hidden")

    def _show(self, x: float, y: float, label: str, seconds: float, *extra: str) -> None:
        argv = [sys.executable, "-m", "friday.screen.overlay", f"{x:.0f}", f"{y:.0f}", label, str(seconds), *extra]
        try:
            self.procs.append(subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        except OSError:
            pass

    def guide(self, steps: list[tuple[float, float, str]], first: int = 1, timeout: float = 120.0,
              area: tuple[float, float, float, float] | None = None) -> "Guide | None":
        """Numbered steps with arrows, that follow your clicks (screen/guide.py), on the display `area`
        (x, y, w, h in global points; None for the main one). None if it can't start."""
        spec = {"steps": [{"x": round(x), "y": round(y), "label": label[:80], "n": first + i}
                          for i, (x, y, label) in enumerate(steps)], "timeout": timeout,
                "area": [round(v) for v in area] if area else None}
        try:
            p = subprocess.Popen([sys.executable, "-m", "friday.screen.guide"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            p.stdin.write(json.dumps(spec, ensure_ascii=False) + "\n")  # type: ignore[union-attr]
            p.stdin.flush()  # type: ignore[union-attr]
        except OSError:
            return None
        self.procs.append(p)
        return Guide(p, len(steps))

    def clear(self) -> None:
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        self.procs.clear()


class Guide:
    """The steps on screen, and how far you have followed them."""

    def __init__(self, proc, count: int) -> None:
        self.proc, self.count = proc, count
        self.followed = 0
        self._lines: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                self._lines.put(line.strip())
        except (OSError, ValueError):
            pass
        self._lines.put("")  # it has gone

    def wait(self, stop: threading.Event, interrupted: Callable[[], bool] = lambda: False) -> str:
        """Until you have followed every step ("done"), it timed out ("timeout"), she was stopped
        ("stopped"), you typed to her ("told"), or it went away ("gone")."""
        while True:
            if stop.is_set():
                self.close()
                return "stopped"
            if interrupted():
                self.close()
                return "told"
            try:
                line = self._lines.get(timeout=0.1)
            except queue.Empty:
                continue
            if line.startswith("clicked "):
                self.followed = max(self.followed, int(line.split()[1]))
            elif line in {"done", "timeout"}:
                self.close()
                return line
            elif line == "":
                return "gone"

    def close(self) -> None:
        """Take the steps away, and wait until they are gone (so the next screenshot doesn't show them)."""
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except (OSError, ValueError):
                pass
            deadline = time.monotonic() + 1.0
            while self.proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            if self.proc.poll() is None:
                self.proc.terminate()


class NoOverlay:
    def point(self, x: float, y: float, label: str = "") -> None:
        pass

    def flash(self, x: float, y: float) -> None:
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


def render_png(label: str) -> tuple[bytes, int, int, int, int]:
    """The pointer as PNG bytes: drawn by macOS when it can (labels in any script, see
    drawing.py), else by Pillow. Returns (png, width_pt, height_pt, ring_x_pt, ring_y_pt)."""
    from . import drawing

    if drawing.available():
        try:
            return drawing.label_png(label, RING, ACCENT)
        except Exception:  # never lose the pointer over a drawing problem
            pass
    import io

    img, w_pt, h_pt, ox, oy = render(label)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), w_pt, h_pt, ox, oy


def _show_mac(x: float, y: float, label: str, seconds: float, hidden: bool = False) -> None:  # pragma: no cover
    from .appkit import FloatingPanel

    png, w_pt, h_pt, ox, oy = render_png(label)
    panel = FloatingPanel(hidden_from_screenshots=hidden)
    panel.show(png, x - ox, y - oy, w_pt, h_pt)
    panel.pump(seconds)
    panel.hide()


if __name__ == "__main__":  # pragma: no cover
    _x, _y, _label, _secs = sys.argv[1:5]
    if sys.platform == "darwin":
        _show_mac(float(_x), float(_y), _label, float(_secs), hidden="hidden" in sys.argv[5:])
