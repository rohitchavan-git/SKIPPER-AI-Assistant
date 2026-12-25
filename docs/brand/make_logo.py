"""SKIPPER's logo: his talk capsule, his glowing dot, and beside it the waveform of
"रोहित चव्हाण" (Rohit Chavan), spoken by macOS's Hindi voice, Lekha.
Writes icon.svg (128 px and up), icon-small.svg (under 128 px) and banner.svg (the README).
`python3 make_logo.py --from-voice` measures the name again (macOS's `say`); README.md says how to make PNGs."""
import array
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

NAME = "रोहित चव्हाण"
VOICE = "Lekha"
# The name's loudness, start to finish, in equal parts (from name_levels): रो-हित, the gap, च-व्हा-ण
LEVELS = [0.49, 0.84, 0.79, 0.51, 0.61, 0.14, 0.14, 0.75, 0.72, 0.34, 0.24, 0.84, 1.0, 0.75, 0.43]
LEVELS_SMALL = [0.82, 0.73, 0.43, 0.78, 0.36, 1.0, 0.75]  # the same in 7 parts: small sizes, the menu bar (ui.py)


def name_levels(n: int, floor: float = 0.14, curve: float = 0.75) -> list[float]:
    """Say NAME and measure it: RMS in 10 ms frames, silence trimmed, split into n equal parts,
    each part's loudness relative to the loudest (a gentle curve, and a floor so every bar shows)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "name.wav"
        subprocess.run(["say", "-v", VOICE, "-o", str(path), "--data-format=LEI16@16000", NAME], check=True)
        with wave.open(str(path)) as w:
            rate = w.getframerate()
            pcm = array.array("h", w.readframes(w.getnframes()))
    step = rate // 100
    rms = [math.sqrt(sum(x * x for x in pcm[i:i + step]) / step) for i in range(0, len(pcm) - step, step)]
    voiced = [i for i, r in enumerate(rms) if r > 0.04 * max(rms)]
    rms = rms[voiced[0]:voiced[-1] + 1]
    parts = [rms[round(k * len(rms) / n):round((k + 1) * len(rms) / n)] for k in range(n)]
    loud = [math.sqrt(sum(r * r for r in p) / len(p)) for p in parts]
    return [round(max(floor, (v / max(loud)) ** curve), 2) for v in loud]


DEFS = """
  <linearGradient id="bg" x1="0" y1="100" x2="0" y2="924" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#4B5D96"/><stop offset="0.55" stop-color="#2C376A"/><stop offset="1" stop-color="#19203F"/>
  </linearGradient>
  <radialGradient id="sheen" cx="512" cy="90" r="620" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#fff" stop-opacity="0.20"/><stop offset="0.6" stop-color="#fff" stop-opacity="0.03"/>
    <stop offset="1" stop-color="#fff" stop-opacity="0"/>
  </radialGradient>
  <linearGradient id="ink" x1="0" y1="400" x2="0" y2="624" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#B4CEFF"/>
  </linearGradient>
  <linearGradient id="glass" x1="0" y1="380" x2="0" y2="644" gradientUnits="userSpaceOnUse">
    <stop offset="0" stop-color="#fff" stop-opacity="0.16"/><stop offset="1" stop-color="#fff" stop-opacity="0.05"/>
  </linearGradient>
  <radialGradient id="dot" cx="0.40" cy="0.36" r="0.70">
    <stop offset="0" stop-color="#FFFFFF"/><stop offset="0.45" stop-color="#CFE1FF"/><stop offset="1" stop-color="#7BA9FF"/>
  </radialGradient>
  <filter id="glow" x="-150%" y="-150%" width="400%" height="400%"><feGaussianBlur stdDeviation="30"/></filter>
  <filter id="tileshadow" x="-20%" y="-20%" width="140%" height="150%">
    <feDropShadow dx="0" dy="14" stdDeviation="16" flood-color="#000" flood-opacity="0.32"/></filter>
  <filter id="lift" x="-30%" y="-30%" width="160%" height="170%">
    <feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#070B24" flood-opacity="0.5"/></filter>"""

TILE = """
<rect x="100" y="100" width="824" height="824" rx="186" fill="url(#bg)" filter="url(#tileshadow)"/>
<rect x="100" y="100" width="824" height="824" rx="186" fill="url(#sheen)"/>
<rect x="102" y="102" width="820" height="820" rx="184" fill="none" stroke="#fff" stroke-opacity="0.30" stroke-width="4"/>"""


def capsule(levels, x=160, w=704, h=284, cy=512, bar_w=None):
    """His talk capsule: glass, his dot on the left, the name's waveform after it, centred on one line."""
    y, r = cy - h / 2, h / 2
    dot_x, dot_r = x + r, h * 0.23
    left, right = dot_x + dot_r + 58, x + w - r * 0.62
    pitch = (right - left) / len(levels)
    bw = bar_w or pitch * 0.62
    tall = h - 96
    bars = "".join(
        f'<rect x="{left + i * pitch + (pitch - bw) / 2:.1f}" y="{cy - tall * v / 2:.1f}" width="{bw:.1f}" '
        f'height="{tall * v:.1f}" rx="{bw / 2:.1f}" fill="url(#ink)"/>' for i, v in enumerate(levels))
    return (f'<g filter="url(#lift)"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#glass)" '
            f'stroke="#fff" stroke-opacity="0.5" stroke-width="6"/>'
            f'<circle cx="{dot_x}" cy="{cy}" r="{dot_r * 2:.0f}" fill="#8DB6FF" opacity="0.85" filter="url(#glow)"/>'
            f'<circle cx="{dot_x}" cy="{cy}" r="{dot_r:.1f}" fill="url(#dot)"/>{bars}</g>')


def svg(w, h, body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f"<defs>{DEFS}{defs}</defs>{body}</svg>\n")


def write(levels=LEVELS, small=LEVELS_SMALL, folder=Path(".")):
    (folder / "icon.svg").write_text(svg(1024, 1024, TILE + capsule(levels)))
    (folder / "icon-small.svg").write_text(svg(1024, 1024, TILE + capsule(small, x=150, w=724, h=330)))
    card = """<linearGradient id="card" x1="0" y1="0" x2="0" y2="400" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="#2F3B70"/><stop offset="1" stop-color="#141A36"/></linearGradient>
<radialGradient id="cardsheen" cx="300" cy="-40" r="700" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="#fff" stop-opacity="0.16"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>
<linearGradient id="word" x1="0" y1="120" x2="0" y2="215" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="#FFFFFF"/><stop offset="1" stop-color="#C2D6FF"/></linearGradient>"""
    (folder / "banner.svg").write_text(svg(1280, 400, f"""
<rect width="1280" height="400" rx="40" fill="url(#card)"/><rect width="1280" height="400" rx="40" fill="url(#cardsheen)"/>
<rect x="1.5" y="1.5" width="1277" height="397" rx="39" fill="none" stroke="#fff" stroke-opacity="0.28" stroke-width="3"/>
<g transform="translate(64 50) scale(0.29)">{TILE}{capsule(levels)}</g>
<text x="418" y="190" font-family="-apple-system, system-ui, Helvetica Neue, sans-serif" font-weight="600"
 font-size="112" letter-spacing="24" fill="url(#word)">SKIPPER</text>
<text x="422" y="240" font-family="-apple-system, system-ui, Helvetica Neue, sans-serif" font-size="25"
 letter-spacing="0.5" fill="#C8DAFF" fill-opacity="0.78"><tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">S</tspan>mart <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">K</tspan>eystroke &amp; <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">I</tspan>ntelligent <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">P</tspan>ersonal <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">P</tspan>latform <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">E</tspan>xecutor for <tspan font-weight="700" fill="#FFFFFF" fill-opacity="1">R</tspan>ohit</text>
<text x="422" y="296" font-family="-apple-system, system-ui, Helvetica Neue, sans-serif" font-size="36"
 fill="#C8DAFF" fill-opacity="0.95">At your service.</text>
<text x="422" y="346" font-family="-apple-system, system-ui, Helvetica Neue, sans-serif" font-size="24"
 letter-spacing="0.4" fill="#C8DAFF" fill-opacity="0.72">Say <tspan font-weight="600" fill="#FFFFFF" fill-opacity="1">“Rohit”</tspan> and he wakes up  ·  or set your own wake word</text>
""", card))


if __name__ == "__main__":
    if "--from-voice" in sys.argv:
        write(name_levels(15), name_levels(7))
        print("7 parts (LEVELS_SMALL, and MENU_BAR_LEVELS in ui.py):", name_levels(7))
    else:
        write()
