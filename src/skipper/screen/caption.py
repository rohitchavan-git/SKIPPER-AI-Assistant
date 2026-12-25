"""His replies as text on screen, instead of a voice.

A caption bubble near the bottom of the main display, like subtitles. Clicks
pass through it and it never takes focus (the same kind of window as the
pointer, see appkit.py), so it can sit over whatever you are working in.

One helper process (`python -m skipper.screen.caption <name>`) stays up while
SKIPPER runs and reads JSON lines on stdin:
    {"text": "..."}   add a sentence to the bubble
    {"clear": true}   hide it now
Sentences of one reply stack up in the bubble (the last few lines are kept),
and it goes away once there has been time to read what's new. A reply that
comes after the bubble has gone starts a fresh one. When SKIPPER exits, the
helper sees its stdin close, keeps the last caption up until it has been
read, and then exits too.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from dataclasses import dataclass, field

WIDTH_PT = 600  # widest the bubble gets, in points
MAX_LINES = 5  # older lines scroll off the top
BOTTOM_PT = 96  # gap between the bubble and the bottom of the screen
ACCENT = (88, 150, 255)  # Skydive blue


def reading_secs(text: str) -> float:
    """How long a sentence stays up: about 3 words a second, at least 3 s."""
    return min(12.0, max(3.0, 1.5 + len(text.split()) / 3.0))


@dataclass
class CaptionState:
    """What the bubble shows and until when. Times are time.monotonic()."""

    sentences: list[str] = field(default_factory=list)
    hide_at: float = 0.0

    def add(self, text: str, now: float) -> bool:
        text = " ".join(text.split())
        if not text:
            return False
        if now >= self.hide_at:  # the last reply has gone: start a fresh bubble
            self.sentences = []
            self.hide_at = now
        self.sentences = (self.sentences + [text])[-12:]
        self.hide_at = min(self.hide_at + reading_secs(text), now + 20.0)
        return True

    def clear(self) -> None:
        self.sentences = []
        self.hide_at = 0.0

    def visible(self, now: float) -> bool:
        return bool(self.sentences) and now < self.hide_at

    @property
    def text(self) -> str:
        return " ".join(self.sentences)


# ---- drawing ------------------------------------------------------------------


def _font(size: int, bold: bool = False):
    from PIL import ImageFont

    paths = ["/System/Library/Fonts/SFNS.ttf", "/System/Library/Fonts/Helvetica.ttc",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf"]
    for path in paths:
        try:
            font = ImageFont.truetype(path, size)
            if bold:
                try:
                    font.set_variation_by_name("Semibold")
                except (OSError, ValueError, AttributeError):
                    pass
            return font
        except OSError:
            continue
    return ImageFont.load_default()


def wrap(text: str, fits) -> list[str]:
    """Greedy word wrap: `fits(line)` says whether a line is narrow enough."""
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and not fits(trial):
            lines.append(line)
            line = word
        else:
            line = trial
    if line:
        lines.append(line)
    return lines


def render(text: str, name: str = "SKIPPER", scale: int = 2):
    """The bubble as an RGBA image at `scale` pixels per point.
    Returns (image, width_pt, height_pt)."""
    from PIL import Image, ImageDraw

    body, head = _font(17 * scale), _font(11 * scale, bold=True)
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    pad, line_h, head_h = 18, 24, 20
    inner = WIDTH_PT - 2 * pad
    lines = wrap(text, lambda s: probe.textlength(s, font=body) / scale <= inner)[-MAX_LINES:]
    widest = max((probe.textlength(s, font=body) / scale for s in lines), default=0)
    title = name.upper()
    w_pt = int(max(widest, probe.textlength(title, font=head) / scale + 14) + 2 * pad)
    h_pt = int(pad + head_h + line_h * len(lines) + pad - 4)
    img = Image.new("RGBA", (w_pt * scale, h_pt * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w_pt * scale - 1, h_pt * scale - 1], radius=16 * scale,
                        fill=(24, 24, 27, 255), outline=(255, 255, 255, 40), width=scale)
    dot_y = (pad + 7) * scale
    d.ellipse([pad * scale, dot_y - 4 * scale, (pad + 8) * scale, dot_y + 4 * scale], fill=ACCENT + (255,))
    d.text(((pad + 14) * scale, dot_y), title, font=head, fill=(235, 235, 240, 200), anchor="lm")
    y = pad + head_h
    for s in lines:
        d.text((pad * scale, (y + line_h / 2) * scale), s, font=body, fill=(255, 255, 255, 255), anchor="lm")
        y += line_h
    return img, w_pt, h_pt


def render_png(text: str, name: str = "SKIPPER") -> tuple[bytes, int, int]:
    """The bubble as PNG bytes: drawn by macOS when it can, so Hindi, Marathi and every other
    script come out right (see drawing.py), else by Pillow. Returns (png, width_pt, height_pt)."""
    from . import drawing

    if drawing.available():
        try:
            return drawing.caption_png(text, name, WIDTH_PT, MAX_LINES, ACCENT)
        except Exception:  # never lose a caption over a drawing problem
            pass
    import io

    img, w_pt, h_pt = render(text, name)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue(), w_pt, h_pt


# ---- SKIPPER's side ------------------------------------------------------------


class Captions:
    """Sends his sentences to the caption helper, starting it on first use."""

    def __init__(self, name: str = "SKIPPER") -> None:
        self.name = name
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._broken = False

    def show(self, text: str) -> None:
        self._send({"text": text})

    def clear(self) -> None:
        if self._proc is not None:
            self._send({"clear": True})

    def close(self) -> None:
        """Let go of the helper. It keeps the last caption up until it has been read,
        then exits on its own (the same happens when SKIPPER exits)."""
        with self._lock:
            proc, self._proc = self._proc, None
        if proc and proc.poll() is None:
            try:
                proc.stdin.close()  # type: ignore[union-attr]
            except OSError:
                pass

    def _send(self, msg: dict) -> None:
        line = (json.dumps(msg) + "\n").encode("utf-8")
        with self._lock:
            if self._broken:
                return
            for _ in range(2):  # restart the helper once if it died
                if self._proc is None or self._proc.poll() is not None:
                    try:
                        self._proc = subprocess.Popen(
                            [sys.executable, "-m", "skipper.screen.caption", self.name],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    except OSError:
                        self._broken = True
                        return
                try:
                    self._proc.stdin.write(line)  # type: ignore[union-attr]
                    self._proc.stdin.flush()  # type: ignore[union-attr]
                    return
                except (BrokenPipeError, OSError):
                    self._proc = None
            self._broken = True


# ---- the helper process -------------------------------------------------------


def serve(panel, fd: int, name: str = "SKIPPER", clock=None, where=None) -> None:
    """The helper's loop. `panel` shows and hides a picture (appkit.FloatingPanel);
    `fd` is where SKIPPER's JSON lines arrive. When SKIPPER exits (a one-off
    `skipper chat "..."` exits as soon as it has replied) the last caption stays
    up until it has been read, then the helper exits too. `where()` gives the
    display to show it on (displays.Display); the main one if not given."""
    import os
    import select
    import time

    from .displays import Display

    clock = clock or time.monotonic

    def display():
        try:
            return where() if where else Display(1, 0.0, 0.0, panel.screen_w, panel.screen_h)
        except Exception:
            return Display(1, 0.0, 0.0, panel.screen_w, panel.screen_h)

    state = CaptionState()
    buf = b""
    listening = True
    shown = changed = False
    while True:
        if listening and select.select([fd], [], [], 0.05)[0]:
            chunk = os.read(fd, 65536)
            if not chunk:
                listening = False  # SKIPPER has gone; finish showing what he said
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                if msg.get("clear"):
                    state.clear()
                elif isinstance(msg.get("text"), str):
                    changed = state.add(msg["text"], clock()) or changed
        if state.visible(clock()):
            if changed:
                png, w_pt, h_pt = render_png(state.text, name)
                d = display()  # the display you're on: bottom centre
                panel.show(png, d.x + (d.w - w_pt) / 2, d.y + d.h - BOTTOM_PT - h_pt, w_pt, h_pt)
                shown, changed = True, False
        else:
            if shown:
                panel.hide()
                shown = changed = False
            if not listening:
                return
        panel.pump(0.01 if listening else 0.05)


def main(argv: list[str], fd: int) -> None:
    """The helper process: a caption window left out of screenshots, so the model never reads
    his own caption, or misses what it covers."""
    from .appkit import FloatingPanel
    from .displays import pointer_display

    serve(FloatingPanel(hidden_from_screenshots=True), fd, argv[1] if len(argv) > 1 else "SKIPPER",
          where=pointer_display)


if __name__ == "__main__":  # pragma: no cover - needs a display
    if sys.platform == "darwin":
        main(sys.argv, sys.stdin.fileno())
