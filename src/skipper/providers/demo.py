"""Scripted replies, streamed in small pieces like a real model: try the voice,
the actions and the whole loop with no key and no network."""

from __future__ import annotations

import re
import time
from typing import Iterator


class DemoProvider:
    def __init__(self, name: str = "Skipper", title: str = "Boss", delay: float = 0.015) -> None:
        self.name = "demo"
        self.her = name
        self.title = title
        self.delay = delay

    def reply(self, text: str) -> str:
        t = text.lower()
        if re.search(r"\b(who|what) are you\b|\byour name\b", t):
            return (f"I'm {self.her}, your personal assistant. Right now I'm running in demo mode, "
                    f"so my wit is scripted. Plug in a model and I'll think for real, {self.title}.")
        if "joke" in t:
            return ("Why did the AI cross the road? It calculated a ninety eight percent chance "
                    "the other side had better Wi-Fi.")
        if re.search(r"\b(music|song|playlist)\b", t):
            return "Putting some music on.\n>> youtube lofi hip hop radio\nEnjoy."
        if "weather" in t:
            return "I can't see the sky from in here, but I can look it up.\n>> search weather today"
        if "remember" in t:
            fact = re.sub(r"^.*?\bremember\b\s*(that\s+)?", "", text, flags=re.I).strip(" .") or "you like demos"
            return f"Noted. I'll remember that.\n>> remember {fact}"
        if "note" in t:
            return "Saved to your notes.\n>> note " + re.sub(r"^.*?\bnote\b\s*(that\s+)?", "", text, flags=re.I).strip()
        return (f"Demo mode, {self.title}. You said: {text.strip().rstrip('.?!')}. "
                "Give me a model key and I'll have a proper answer for you.")

    def stream(self, system: str, messages: list[dict]) -> Iterator[str]:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        reply = self.reply(last if isinstance(last, str) else "")
        for i in range(0, len(reply), 6):
            if self.delay:
                time.sleep(self.delay)
            yield reply[i : i + 6]

    def step(self, system: str, prompt: str, image: bytes, mime: str, schema: dict) -> dict:
        """A harmless scripted screen step: point at the middle of the screen and finish.
        Never clicks or types, whatever the control level."""
        m = re.search(r"(\d+)x(\d+) pixels", prompt)
        w, h = (int(m.group(1)), int(m.group(2))) if m else (1000, 600)
        return {
            "say": f"Demo mode, {self.title}: I can see your screen, and this is where I'd start. "
                   "Plug in ChatGPT and I'll do it for real.",
            "actions": [{"do": "point", "x": w // 2, "y": h // 2, "to_x": None, "to_y": None,
                         "text": "I'd start here", "amount": None}],
            "status": "done",
            "question": None,
        }
