"""Screenshots the model can aim at.

One display is captured (the one you are using: see displays.py), shrunk to
the size the model reads (shortest side 768, longest at most 2048), and given
a light grid every 100 pixels labelled with its coordinates. The model answers
in pixels of that image; `Shot.to_screen()` turns them back into global screen
points for the mouse, on whichever display it was.
"""

from __future__ import annotations

import io
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

GRID = 100
SHORT_SIDE = 768
LONG_SIDE = 2048


class ScreenUnavailable(RuntimeError):
    """Can't see the screen. The message says how to fix it."""


@dataclass
class Shot:
    data: bytes  # the encoded image sent to the model
    mime: str
    width: int  # image pixels
    height: int
    screen_w: float  # the display's size, in points
    screen_h: float
    left: float = 0.0  # the display's top left, in global points (0, 0 for the main display)
    top: float = 0.0
    display: int = 1  # which display (1 is the main one) of how many
    displays: int = 1
    chosen: bool = False  # the model asked for this display

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        x = min(max(x, 0), self.width - 1)
        y = min(max(y, 0), self.height - 1)
        return (round(self.left + x * self.screen_w / self.width, 1),
                round(self.top + y * self.screen_h / self.height, 1))

    def to_image(self, sx: float, sy: float) -> tuple[int, int]:
        return (round((sx - self.left) * self.width / self.screen_w),
                round((sy - self.top) * self.height / self.screen_h))

    @property
    def area(self) -> tuple[float, float, float, float]:
        """The display, in global points: (x, y, w, h)."""
        return self.left, self.top, self.screen_w, self.screen_h


def target_size(width: int, height: int, short: int = SHORT_SIDE, long: int = LONG_SIDE) -> tuple[int, int]:
    """The largest size within the model's image limits, keeping the aspect ratio. Never enlarges."""
    scale = min(1.0, short / min(width, height), long / max(width, height))
    return max(1, round(width * scale)), max(1, round(height * scale))


def draw_grid(image, step: int = GRID):
    """A faint coordinate grid with labels, drawn on a copy of the image."""
    from PIL import Image, ImageDraw

    base = image.convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = base.size
    for x in range(step, w, step):
        d.line([(x, 0), (x, h)], fill=(255, 0, 170, 60), width=1)
        _label(d, (x + 2, 1), str(x))
    for y in range(step, h, step):
        d.line([(0, y), (w, y)], fill=(255, 0, 170, 60), width=1)
        _label(d, (2, y + 1), str(y))
    return Image.alpha_composite(base, layer).convert("RGB")


def _label(d, xy, text: str) -> None:
    x, y = xy
    d.rectangle([x - 1, y - 1, x + 6 * len(text) + 1, y + 10], fill=(255, 255, 255, 150))
    d.text((x, y - 1), text, fill=(200, 0, 130, 255))


def encode(image, quality: int = 85) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def prepare(image, screen_w: float, screen_h: float, grid: bool = True, display=None, count: int = 1,
            chosen: bool = False) -> Shot:
    from PIL import Image

    w, h = target_size(*image.size)
    small = image.convert("RGB").resize((w, h), Image.LANCZOS)
    if grid:
        small = draw_grid(small)
    shot = Shot(encode(small), "image/jpeg", w, h, screen_w, screen_h)
    if display is not None:
        shot.left, shot.top, shot.display, shot.displays, shot.chosen = display.x, display.y, display.number, count, chosen
    return shot


class _Choosing:
    """Which display the next look is of: the one asked for (pin), else the one you are using."""

    pinned: int | None = None

    def pin(self, number: int | None) -> None:
        self.pinned = number


class MacScreen(_Choosing):
    """One display through `screencapture` (pointer included, no shutter sound)."""

    def __init__(self, grid: bool = True) -> None:
        self.grid = grid

    def ready(self) -> str | None:
        from . import macos

        if not macos.can_record_screen():
            macos.ask_screen_recording()
            return ("I need Screen Recording permission to see your screen: System Settings > Privacy & Security > "
                    "Screen & System Audio Recording, turn on your terminal app, then restart it.")
        return None

    def grab(self) -> Shot:
        from PIL import Image

        from . import macos

        from . import displays as ds

        every = ds.mac_displays()
        d = ds.pick(every, None if self.pinned else ds.front_window(), macos.cursor(), self.pinned)
        where = ["-D", "1"] if d.number == 1 else ["-R", f"{d.x:g},{d.y:g},{d.w:g},{d.h:g}"]
        with tempfile.TemporaryDirectory(prefix="skipper-") as tmp:
            path = Path(tmp) / "screen.png"
            r = subprocess.run(["screencapture", "-x", "-C", *where, "-t", "png", str(path)],
                               capture_output=True, timeout=15)
            if r.returncode != 0 or not path.exists():
                raise ScreenUnavailable("macOS didn't give me a screenshot. Check Screen Recording for your terminal.")
            with Image.open(path) as im:
                im.load()
                return prepare(im, d.w, d.h, self.grid, d, len(every), self.pinned == d.number)


class FakeScreen(_Choosing):
    """A blank screen of a given size, for tests and demos. With `displays` (displays.Display), it acts as
    several, looking at the one in `using` unless the model asks for another."""

    def __init__(self, width: int = 1440, height: int = 900, grid: bool = False, displays=None,
                 using: int = 1) -> None:
        self.width, self.height, self.grid = width, height, grid
        self.displays, self.using = displays, using
        self.grabs = 0

    def ready(self) -> str | None:
        return None

    def grab(self) -> Shot:
        from PIL import Image

        from .displays import pick

        self.grabs += 1
        if not self.displays:
            return prepare(Image.new("RGB", (self.width * 2, self.height * 2), (40, 44, 52)),
                           self.width, self.height, self.grid)
        d = pick(self.displays, number=self.pinned or self.using)
        return prepare(Image.new("RGB", (int(d.w), int(d.h)), (40, 44, 52)), d.w, d.h, self.grid, d,
                       len(self.displays), self.pinned == d.number)


def create_screen():
    import platform

    if platform.system() == "Darwin":
        return MacScreen()
    raise ScreenUnavailable("Seeing the screen works on macOS for now; Windows and Linux are planned.")
