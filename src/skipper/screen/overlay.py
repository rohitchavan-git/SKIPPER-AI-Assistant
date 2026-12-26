"""Point at something on screen: a ring with a label, for a few seconds.

Runs as its own small process (`python -m skipper.screen.overlay x y label
seconds`) so drawing never blocks SKIPPER. On macOS the ring is a
non-activating panel, the kind tooltips use: see-through, always on top,
clicks pass through it, and it never takes focus from the app you (or he)
are typing into (see appkit.py). The picture is drawn with Pillow.
Elsewhere pointing is skipped and he just says where to look.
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


STAY_S = 8 * 3600  # a drawing stays this long at most, unless you clear it first (Q15)


class Overlay:
    def __init__(self, seconds: float = 3.5) -> None:
        self.seconds = seconds
        self.procs: list[subprocess.Popen] = []
        self.drawings: list[subprocess.Popen] = []  # circles, arrows and notes that stay (Q15)

    def point(self, x: float, y: float, label: str = "") -> None:
        self._show(x, y, label[:80], self.seconds)

    def flash(self, x: float, y: float) -> None:
        """A quick ring where he pressed something without moving your pointer."""
        self._show(x, y, "", 0.8)

    def ring(self, x: float, y: float, label: str, seconds: float = 1.2) -> None:
        """The ring on the control he's about to click, with what he'll do ("Click “Send”"), just before he
        does it (Q14)."""
        self._show(x, y, label[:80], seconds)

    def chip(self, x: float, y: float, text: str, seconds: float = 4.0) -> None:
        """A note beside your pointer: "You have control" when he lets go (Q12)."""
        self._shapes([{"kind": "note", "x": round(x) + 18, "y": round(y) + 18, "text": text[:80]}], seconds)

    def draw(self, shapes: list[dict]) -> None:
        """Circles, arrows and notes that stay on screen, across apps, until clear_drawings() (Q15)."""
        proc = self._shapes(shapes, STAY_S)
        if proc is not None:
            self.drawings.append(proc)

    def clear_drawings(self, last: bool = False) -> int:
        """Take every drawing away ("clear my screen"), or only the newest ("remove the last one"). Returns how
        many went."""
        self.drawings = [p for p in self.drawings if p.poll() is None]  # ones that ended by themselves
        gone = self.drawings[-1:] if last else list(self.drawings)
        for p in gone:
            p.terminate()
        self.drawings = self.drawings[:-1] if last else []
        return len(gone)

    def _shapes(self, shapes: list[dict], seconds: float):
        argv = [sys.executable, "-m", "skipper.screen.overlay", "--shapes", json.dumps(shapes, ensure_ascii=False),
                str(seconds)]
        try:
            proc = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        self.procs.append(proc)
        return proc

    def _show(self, x: float, y: float, label: str, seconds: float) -> None:
        """Rings are left out of screenshots, so the model never takes his own ring for part of the screen."""
        argv = [sys.executable, "-m", "skipper.screen.overlay", f"{x:.0f}", f"{y:.0f}", label, str(seconds)]
        try:
            self.procs.append(subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        except OSError:
            pass

    def guide(self, steps: list[tuple[float, float, str]], first: int = 1, timeout: float = 120.0,
              area: tuple[float, float, float, float] | None = None, halos: list[str] | None = None) -> "Guide | None":
        """Numbered steps with arrows, that follow your clicks (screen/guide.py), on the display `area`
        (x, y, w, h in global points; None for the main one). None if it can't start."""
        halos = halos or []
        spec = {"steps": [{"x": round(x), "y": round(y), "label": label[:80], "n": first + i,
                           "halo": halos[i] if i < len(halos) else ""}
                          for i, (x, y, label) in enumerate(steps)], "timeout": timeout,
                "area": [round(v) for v in area] if area else None}
        try:
            p = subprocess.Popen([sys.executable, "-m", "skipper.screen.guide"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            p.stdin.write(json.dumps(spec, ensure_ascii=False) + "\n")  # type: ignore[union-attr]
            p.stdin.flush()  # type: ignore[union-attr]
        except OSError:
            return None
        self.procs.append(p)
        return Guide(p, len(steps))

    def ask_card(self, spec: dict, on_answer: Callable[[bool], None]) -> "Card | None":
        """The question at the button (screen/card.py): a ring on the control and a card beside it. A click
        on its Yes or No calls on_answer. None if it can't start."""
        try:
            p = subprocess.Popen([sys.executable, "-m", "skipper.screen.card"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            p.stdin.write(json.dumps(spec, ensure_ascii=False) + "\n")  # type: ignore[union-attr]
            p.stdin.flush()  # type: ignore[union-attr]
        except OSError:
            return None
        self.procs.append(p)
        return Card(p, on_answer)

    def choices(self, spots: list[dict], on_pick: Callable[[int], None],
                area: tuple[float, float, float, float] | None = None, timeout: float = 120.0) -> "Choices | None":
        """Numbered badges to choose from (screen/choices.py). A click on one calls on_pick with its number.
        None if it can't start."""
        spec = {"spots": spots, "area": [round(v) for v in area] if area else None, "timeout": timeout}
        try:
            p = subprocess.Popen([sys.executable, "-m", "skipper.screen.choices"], stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            p.stdin.write(json.dumps(spec) + "\n")  # type: ignore[union-attr]
            p.stdin.flush()  # type: ignore[union-attr]
        except OSError:
            return None
        self.procs.append(p)
        return Choices(p, on_pick)

    def clear(self) -> None:
        """Rings, steps and cards of the task that ended. Drawings stay until you clear them (Q15)."""
        for p in self.procs:
            if p.poll() is None and p not in self.drawings:
                p.terminate()
        self.procs = [p for p in self.procs if p in self.drawings]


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
        """Until you have followed every step ("done"), it timed out ("timeout"), he was stopped
        ("stopped"), you typed to him ("told"), or it went away ("gone")."""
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


class Card:
    """The card on screen: tells on_answer when you click Yes or No on it."""

    def __init__(self, proc, on_answer: Callable[[bool], None]) -> None:
        self.proc, self.on_answer = proc, on_answer
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                word = line.strip()
                if word in {"yes", "no"}:
                    self.on_answer(word == "yes")
        except (OSError, ValueError):
            pass

    def close(self) -> None:
        """Take it away (you answered, here or in the panel or by voice)."""
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except (OSError, ValueError):
                pass
            deadline = time.monotonic() + 0.5
            while self.proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.02)
            if self.proc.poll() is None:
                self.proc.terminate()


class Choices(Card):
    """The numbered badges on screen: tells on_answer the number of the one you click."""

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                word, _, n = line.strip().partition(" ")
                if word == "picked" and n.isdigit():
                    self.on_answer(int(n))
        except (OSError, ValueError):
            pass


class NoOverlay:
    def point(self, x: float, y: float, label: str = "") -> None:
        pass

    def flash(self, x: float, y: float) -> None:
        pass

    def clear(self) -> None:
        pass

    def ring(self, x: float, y: float, label: str, seconds: float = 1.2) -> None:
        pass

    def chip(self, x: float, y: float, text: str, seconds: float = 4.0) -> None:
        pass

    def draw(self, shapes: list[dict]) -> None:
        pass

    def clear_drawings(self, last: bool = False) -> int:
        return 0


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


def render_shapes(shapes: list[dict], scale: int = 2, contrast: bool = False):
    """Circles, arrows and notes as one transparent RGBA image covering all of them. Returns (image, left_pt,
    top_pt, width_pt, height_pt), in screen points from the top left. Each shape has a dark backing line under
    its blue one, so it reads on any background (Q16); `contrast` (Increase Contrast) makes the lines bolder."""
    from PIL import Image, ImageDraw, ImageFont

    font = None
    for path in ("/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            font = ImageFont.truetype(path, 15 * scale)
            break
        except OSError:
            continue
    font = font or ImageFont.load_default()
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    notes = _notes_by_macos([str(sh.get("text", "")) for sh in shapes if sh.get("kind") not in {"circle", "arrow"}],
                            scale)
    boxes = []
    for sh in shapes:
        x, y = float(sh.get("x", 0)), float(sh.get("y", 0))
        if sh.get("kind") == "circle":
            r = float(sh.get("r") or 40)
            boxes.append((x - r, y - r, x + r, y + r))
        elif sh.get("kind") == "arrow":
            tx, ty = float(sh.get("to_x", x)), float(sh.get("to_y", y))
            boxes.append((min(x, tx), min(y, ty), max(x, tx), max(y, ty)))
        else:
            text = str(sh.get("text", ""))
            if text in notes:
                _, nw, nh = notes[text]
                boxes.append((x, y, x + nw, y + nh))
            else:
                w = probe.textlength(text, font=font) / scale + 24
                boxes.append((x, y, x + w, y + 30))
    if not boxes:
        return Image.new("RGBA", (1, 1), (0, 0, 0, 0)), 0, 0, 1, 1
    pad = 16
    left, top = min(b[0] for b in boxes) - pad, min(b[1] for b in boxes) - pad
    right, bottom = max(b[2] for b in boxes) + pad, max(b[3] for b in boxes) + pad
    w_pt, h_pt = int(right - left), int(bottom - top)
    img = Image.new("RGBA", (w_pt * scale, h_pt * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    line = (5 if contrast else 4) * scale
    back = (10, 14, 24, 200)

    def at(px: float, py: float) -> tuple[float, float]:
        return (px - left) * scale, (py - top) * scale

    for sh in shapes:
        x, y = at(float(sh.get("x", 0)), float(sh.get("y", 0)))
        if sh.get("kind") == "circle":
            r = float(sh.get("r") or 40) * scale
            for colour, width in ((back, line + 3 * scale), (ACCENT, line)):
                d.ellipse([x - r, y - r, x + r, y + r], outline=colour, width=width)
        elif sh.get("kind") == "arrow":
            tx, ty = at(float(sh.get("to_x", 0)), float(sh.get("to_y", 0)))
            import math

            ang = math.atan2(ty - y, tx - x)
            head = 16 * scale
            wings = [(tx - head * math.cos(ang - 0.45), ty - head * math.sin(ang - 0.45)),
                     (tx - head * math.cos(ang + 0.45), ty - head * math.sin(ang + 0.45))]
            for colour, width in ((back, line + 3 * scale), (ACCENT, line)):
                d.line([(x, y), (tx, ty)], fill=colour, width=width)
                d.polygon([(tx, ty), *wings], fill=colour)
        elif str(sh.get("text", "")) in notes:  # drawn by macOS: Hindi and Marathi shaped properly (drawing.py)
            note = notes[str(sh.get("text", ""))][0]
            img.alpha_composite(note, (int(x), int(y)))
        else:
            text = str(sh.get("text", ""))
            w = probe.textlength(text, font=font) + 24 * scale
            d.rounded_rectangle([x, y, x + w, y + 30 * scale], radius=8 * scale, fill=(29, 29, 31, 240),
                                outline=ACCENT, width=2 * scale)
            d.text((x + 12 * scale, y + 15 * scale), text, font=font, fill=(255, 255, 255, 255), anchor="lm")
    return img, left, top, w_pt, h_pt


def _notes_by_macos(texts: list[str], scale: int) -> dict:
    """Each note drawn by macOS, as {text: (image, width_pt, height_pt)}; empty where it can't (then Pillow)."""
    from . import drawing

    if not texts or not drawing.available():
        return {}
    import io

    from PIL import Image

    out = {}
    for text in texts:
        try:
            png, w, h = drawing.note_png(text, ACCENT, scale)
        except Exception:  # never lose a drawing over a font problem: Pillow draws it
            continue
        out[text] = (Image.open(io.BytesIO(png)).convert("RGBA"), w, h)
    return out


def _shapes_mac(shapes: list[dict], seconds: float) -> None:
    import io

    from .appkit import FloatingPanel

    img, left, top, w_pt, h_pt = render_shapes(shapes, contrast=_increase_contrast())
    buf = io.BytesIO()
    img.save(buf, "PNG")
    panel = FloatingPanel(hidden_from_screenshots=True)
    panel.show(buf.getvalue(), left, top, w_pt, h_pt)
    panel.pump(seconds)
    panel.hide()


def _increase_contrast() -> bool:
    try:
        from AppKit import NSWorkspace

        return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldIncreaseContrast())
    except Exception:
        return False


def _show_mac(x: float, y: float, label: str, seconds: float) -> None:
    from .appkit import FloatingPanel

    png, w_pt, h_pt, ox, oy = render_png(label)
    panel = FloatingPanel(hidden_from_screenshots=True)
    panel.show(png, x - ox, y - oy, w_pt, h_pt)
    panel.pump(seconds)
    panel.hide()


if __name__ == "__main__" and sys.argv[1:2] == ["--shapes"]:  # pragma: no cover
    if sys.platform == "darwin":
        _shapes_mac(json.loads(sys.argv[2]), float(sys.argv[3]))
elif __name__ == "__main__":  # pragma: no cover
    _x, _y, _label, _secs = sys.argv[1:5]
    if sys.platform == "darwin":
        _show_mac(float(_x), float(_y), _label, float(_secs))
