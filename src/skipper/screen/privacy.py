"""The privacy filter (#18): card, Aadhaar, PAN and bank numbers, password fields and one-time codes that
Accessibility can see are painted over before a screenshot leaves the Mac. What Accessibility can't read (a
number inside a picture) isn't caught; the brain's own rules still forbid typing or repeating them."""

from __future__ import annotations

import io
import re

from .safety import text_risk

_OTP = re.compile(r"\b(?:otp|one[- ]time|verification code|security code|ओटीपी)\b.{0,30}?(?<!\d)\d{4,8}(?!\d)|"
                  r"(?<!\d)\d{4,8}(?!\d).{0,30}?\b(?:is your|is the) (?:otp|code|verification code)\b", re.I | re.S)


def private_text(text: str) -> str:
    """Why this on-screen text is kept out of screenshots, or ""."""
    if not text or not text.strip():
        return ""
    why = text_risk(text)
    if why:
        return why
    if _OTP.search(text):
        return "it looks like a one-time code"
    return ""


def mask(data: bytes, mime: str, boxes: list[tuple[int, int, int, int]]) -> bytes:
    """Paint the boxes (x, y, w, h in image pixels) solid, and give the image back in the same format."""
    if not boxes:
        return data
    from PIL import Image, ImageDraw

    img = Image.open(io.BytesIO(data)).convert("RGB")
    d = ImageDraw.Draw(img)
    for x, y, w, h in boxes:
        d.rectangle([x - 2, y - 2, x + w + 2, y + h + 2], fill=(40, 40, 46))
    out = io.BytesIO()
    img.save(out, "PNG" if mime == "image/png" else "JPEG", quality=85)
    return out.getvalue()


def to_image_boxes(shot, frames: list[tuple[float, float, float, float]]) -> list[tuple[int, int, int, int]]:
    """Screen frames (points) to boxes in the screenshot's pixels; ones off this display are dropped."""
    boxes = []
    for fx, fy, fw, fh in frames:
        x0, y0 = shot.to_image(fx, fy)
        x1, y1 = shot.to_image(fx + fw, fy + fh)
        if x1 <= 0 or y1 <= 0 or x0 >= shot.width or y0 >= shot.height:
            continue
        boxes.append((max(0, x0), max(0, y0), max(1, x1 - max(0, x0)), max(1, y1 - max(0, y0))))
    return boxes
