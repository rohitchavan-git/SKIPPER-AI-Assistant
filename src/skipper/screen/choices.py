"""Numbered badges to choose from (Q17): "click the Save button" when there are two of them, or "no, the red one".

Runs as its own process, like the card (card.py):

    python -m skipper.screen.choices     first line of stdin: {"spots": [{"x", "y", "frame", "n"}], "area", "timeout"}

It prints "picked N" when you click a badge, or "timeout", and quits. Closing its stdin (you said or typed which
one) takes the badges away. The rings let clicks through to your app; the badges take their own clicks without
taking focus from it, and both are left out of screenshots.

pick_in() reads a spoken or typed answer: a number ("2", "the second one", "दूसरा", "दुसरा") or the words of one
of the labels ("the red one", "laal wala").
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass

ACCENT = (88, 150, 255)
MAX_CHOICES = 6
BADGE_W, BADGE_H = 36, 30  # points, about; the real badge is measured when it's drawn
MARGIN = 8  # from the edge of the display
GAP = 4  # between two badges that would sit on each other
TIMEOUT_S = 125.0
MAX_WORDS = 7  # a longer sentence is something else you want to say: the brain reads it

Box = tuple[float, float, float, float]


# ---- which one you mean ------------------------------------------------------------------------------------

_NUMBERS = {
    1: "1 first 1st pehla pehle pehli pahla pahila pahile pahili एक पहला पहले पहली पहिला पहिले पहिली",
    2: "2 two second 2nd doosra doosri dusra dusri dusre दो दूसरा दूसरी दूसरे दोन दुसरा दुसरी दुसरे",
    3: "3 three third 3rd teen teesra teesri tisra tisri तीन तीसरा तीसरी तीसरे तिसरा तिसरी तिसरे",
    4: "4 four fourth 4th char chaar chautha chauthi चार चौथा चौथी चौथे",
    5: "5 five fifth 5th paanch panch paanchva paachva पांच पाँच पांचवा पांचवां पाँचवाँ पांचवी पाच पाचवा पाचवी",
    6: "6 six sixth 6th chhah chhe chhatha chhathi छह छः छठा छठी सहा सहावा सहावी",
}
_NUMBER_OF = {word: n for n, words in _NUMBERS.items() for word in words.split()}
# Numbers only when they are the whole answer: inside a sentence they are other words ("the red one", "do it")
_ALONE = {"one": 1, "ek": 1, "do": 2, "don": 2}
_LAST = set("last aakhri akhri aakhiri shevatcha shevatchi आखिरी आख़िरी अंतिम शेवटचा शेवटची शेवटचे".split())
_NOT = set("not isn't dont don't neither none nahi nahin nako mat नहीं नही मत नको नाही".split())
_NO = set("no nope nah na नहीं नही नको नाही ना nahi nahin nako".split())
# The same colour in the four languages, so "laal wala" finds "the red one"
_COLOURS = {
    "red": "red lal laal लाल", "blue": "blue neela neeli nila nili नीला नीली निळा निळी निळे",
    "green": "green hara hari hirva hirvi हरा हरी हिरवा हिरवी हिरवे",
    "yellow": "yellow peela peeli pila pivla pivli पीला पीली पिवळा पिवळी पिवळे",
    "black": "black kala kaala kali kaali काला काली काळा काळी काळे",
    "white": "white safed safaid pandhra pandhri सफेद सफ़ेद पांढरा पांढरी पांढरे",
    "orange": "orange narangi नारंगी", "pink": "pink gulabi गुलाबी", "purple": "purple jamuni baingani जामुनी जांभळा जांभळी",
    "grey": "grey gray",
}
_COLOUR_OF = {word: colour for colour, words in _COLOURS.items() for word in words.split()}
_FILLER = set("the a an one ones that this it is i mean meant want please button link icon option number no in on of at "
              "to and with click choose pick wala wali wale vala vali hai ka ki ke ko se pe par me mein nambar "
              "वाला वाली वाले बटन है का की के को पर में नंबर आहे चा ची चे वर".split())
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _words(text: str) -> list[str]:
    # split on spaces and punctuation, not with \w: it leaves out the vowel signs of Hindi and Marathi
    raw = re.split(r"[\s,.;:!?।\"“”()\[\]/>-]+", (text or "").lower().replace("’", "'").translate(_DIGITS))
    return [_COLOUR_OF.get(w, w) for w in raw if w]


def pick_in(text: str, labels: list[str]) -> int | None:
    """Which of the numbered choices the answer means (1 for the first), or None when it isn't clearly one."""
    words = _words(text)
    while len(words) > 1 and words[0] in _NO:
        words = words[1:]  # "no, the red one"
    if not words or not labels or len(words) > MAX_WORDS or _NOT & set(words):
        return None  # "not the red one" says which one it isn't
    if len(words) == 1 and words[0] in _ALONE:
        n = _ALONE[words[0]]
        return n if n <= len(labels) else None
    if len(words) == 2 and words[0] in {"number", "नंबर", "nambar", "option"} and words[1] in _ALONE:
        n = _ALONE[words[1]]
        return n if n <= len(labels) else None
    said = set(words) - _FILLER
    scores = [len(said & (set(_words(label)) - _FILLER)) for label in labels]
    best = max(scores)
    if best and scores.count(best) == 1:  # a label's own words first: "Plan 2" may be the first badge
        return scores.index(best) + 1
    numbers = {_NUMBER_OF[w] for w in words if w in _NUMBER_OF}
    if _LAST & said:
        numbers.add(len(labels))
    if len(numbers) == 1 and not best:
        n = numbers.pop()
        rest = {w for w in said if w not in _NUMBER_OF and w not in _LAST}
        return n if n <= len(labels) and not rest else None  # "2 minutes" isn't badge 2
    return None


# ---- where the badges go -----------------------------------------------------------------------------------

@dataclass
class Spot:
    x: float  # where he would click, in screen points from the top left
    y: float
    frame: Box | None = None  # the control's outline, when Accessibility knows it
    n: int = 1


def parse(line: str) -> tuple[list[Spot], Box | None, float]:
    try:
        d = json.loads(line)
    except (ValueError, TypeError):
        return [], None, TIMEOUT_S
    if not isinstance(d, dict):
        return [], None, TIMEOUT_S

    def box(v) -> Box | None:
        return tuple(float(n) for n in v) if isinstance(v, (list, tuple)) and len(v) == 4 else None  # type: ignore

    spots = [Spot(float(s["x"]), float(s["y"]), box(s.get("frame")), int(s.get("n") or i))
             for i, s in enumerate((d.get("spots") or [])[:MAX_CHOICES], 1)]
    return spots, box(d.get("area")), float(d.get("timeout") or TIMEOUT_S)


def place(spots: list[Spot], area: Box | None = None, w: float = BADGE_W, h: float = BADGE_H) -> list[tuple[float, float]]:
    """The top left of each badge: at its control's top left corner, just outside it, kept on the display, and
    moved down when it would sit on another badge."""
    out: list[tuple[float, float]] = []
    for s in spots:
        fx, fy = (s.frame[0], s.frame[1]) if s.frame else (s.x - 10, s.y - 10)
        x, y = fx - w * 0.75, fy - h * 0.6
        if area:
            ax, ay, aw, ah = area
            x = min(max(x, ax + MARGIN), ax + aw - MARGIN - w)
            y = min(max(y, ay + MARGIN), ay + ah - MARGIN - h)
        for _ in spots:
            on = [(ox, oy) for ox, oy in out if abs(ox - x) < w + GAP and abs(oy - y) < h + GAP]
            if not on:
                break
            y = max(oy for _, oy in on) + h + GAP
        if area and y + h > area[1] + area[3]:  # no room below: beside the last one instead
            x, y = out[-1][0] + w + GAP, out[-1][1]
        out.append((x, y))
    return out


# ---- the windows (macOS) -----------------------------------------------------------------------------------

def main() -> None:  # pragma: no cover - needs a display
    import threading

    from AppKit import NSApplication, NSColor, NSData, NSImage, NSImageView, NSPanel, NSScreen
    from Foundation import NSMakeRect, NSMakeSize
    from PyObjCTools import AppHelper

    from .appkit import SHARING_NONE
    from .card import RING_PAD, ring_png
    from .drawing import note_png

    spots, area, timeout = parse(sys.stdin.readline())
    if not spots:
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

    class BadgeView(NSImageView):
        def acceptsFirstMouse_(self, event):
            return True  # the first click picks it, without bringing anything forward

        def mouseDown_(self, event):
            finish(f"picked {self.tag()}")

    def show(png, x, y, w, h, n: int = 0):
        """A picture on screen; with n, a badge that takes a click."""
        where = NSMakeRect(x, main_h - y - h, w, h)
        panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(where, 1 << 7, 2, False)  # non-activating
        panel.setOpaque_(False)
        panel.setBackgroundColor_(NSColor.clearColor())
        panel.setHasShadow_(bool(n))
        panel.setIgnoresMouseEvents_(not n)
        panel.setBecomesKeyOnlyIfNeeded_(True)
        panel.setSharingType_(SHARING_NONE)  # not in screenshots
        panel.setLevel_(102 if n else 101)
        panel.setCollectionBehavior_((1 << 0) | (1 << 4) | (1 << 8))
        img = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(png, len(png)))
        img.setSize_(NSMakeSize(w, h))
        view = (BadgeView if n else NSImageView).alloc().initWithFrame_(NSMakeRect(0, 0, w, h))
        view.setImage_(img)
        if n:
            view.setTag_(n)
        panel.setContentView_(view)
        panel.setFrame_display_(where, True)
        panel.orderFrontRegardless()
        return panel

    badges = [note_png(str(s.n), ACCENT) for s in spots]
    w, h = max(b[1] for b in badges), max(b[2] for b in badges)
    panels = []  # kept, so the windows live as long as the loop
    for s in spots:
        if s.frame:
            fx, fy, fw, fh = s.frame
            rw, rh = fw + 2 * RING_PAD, fh + 2 * RING_PAD
            panels.append(show(ring_png(rw, rh, False), fx - RING_PAD, fy - RING_PAD, rw, rh))
    for s, (x, y), (png, bw, bh) in zip(spots, place(spots, area, w, h), badges):
        panels.append(show(png, x, y, bw, bh, s.n))

    def watch_stdin() -> None:  # SKIPPER closes it when you said or typed which one
        for _ in sys.stdin:
            pass
        AppHelper.callAfter(AppHelper.stopEventLoop)

    threading.Thread(target=watch_stdin, daemon=True).start()
    AppHelper.callLater(timeout, lambda: finish("timeout"))
    AppHelper.runEventLoop(installInterrupt=True)


if __name__ == "__main__":  # pragma: no cover
    main()
