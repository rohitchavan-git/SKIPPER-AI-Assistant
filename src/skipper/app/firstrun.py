"""A first run that ends in a real task (plan Q9).

Six short steps, each checked as it happens, in the order that asks the least of you first: a look at what he
does that needs no permission, a brain, Screen Recording, a first task in guide mode ("where's dark mode?"), the
microphone (macOS asks at your first voice press, not before), and the shortcut. Asking him to click and type
(Accessibility, or the override on macOS 27.3) waits until you first choose a level that acts.

Kept in ~/.skipper/first-run.json: which steps are done and when, so the time from welcome to the first task is
measured on your Mac, never sent anywhere. Every step can be skipped, and so can the whole thing.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    text: str
    button: str  # what the window's main button does (the controller knows how)


STEPS = (
    Step("welcome", "Hi, I'm SKIPPER", "I see your screen and use your mouse and keyboard when you ask, in English, "
         "Hindi, Marathi or Hinglish. Here's what I'll never do, without needing any permission yet.", "Show me"),
    Step("brain", "Choose my brain", "I think with ChatGPT (through Codex) or Claude (through Claude Code), on the "
         "plan you already pay for. Install and sign in from here: I never see your sign-in.", "Open Brains"),
    Step("screen", "Let me see your screen", "Screen Recording lets me look when you ask me to. The coach opens "
         "System Settings at the right page and shows which switch to turn on.", "Open the coach"),
    Step("task", "Your first task", "Let's try one: I'll show you where dark mode is, pointing, without clicking "
         "anything.", "Where's dark mode?"),
    Step("voice", "Talk to me", "Press the microphone and say \u201cRohit, what time is it?\u201d. macOS asks once "
         "for the microphone.", "Start listening"),
    Step("shortcut", "Call me from anywhere", "Press the shortcut from any app to open me. Try it now.", "I'll try it"),
)
KEYS = tuple(s.key for s in STEPS)


class FirstRun:
    def __init__(self, home: Path, now=time.time) -> None:
        self.path = Path(home) / "first-run.json"
        self.now = now
        self.state = self._load()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    @property
    def needed(self) -> bool:
        """Show the welcome window? Not once it's finished or skipped."""
        return not self.state.get("finished") and not self.state.get("skipped")

    def start(self) -> None:
        if "started" not in self.state:
            self.state["started"] = self.now()
            self._save()

    def done(self, key: str) -> bool:
        """Mark a step done (the first time only). True when it wasn't done before."""
        if key not in KEYS or key in self.state.setdefault("done", {}):
            return False
        self.start()
        self.state["done"][key] = self.now()
        if all(k in self.state["done"] or k in self.state.get("passed", []) for k in KEYS):
            self.state["finished"] = self.now()
        self._save()
        return True

    def pass_step(self, key: str) -> None:
        """Skip one step for now."""
        if key in KEYS:
            passed = self.state.setdefault("passed", [])
            if key not in passed:
                passed.append(key)
            if all(k in self.state.get("done", {}) or k in passed for k in KEYS):
                self.state["finished"] = self.now()
            self._save()

    def skip(self) -> None:
        """Skip the whole thing: the welcome window doesn't come back."""
        self.state["skipped"] = self.now()
        self._save()

    def current(self) -> Step | None:
        done, passed = self.state.get("done", {}), self.state.get("passed", [])
        return next((s for s in STEPS if s.key not in done and s.key not in passed), None)

    def position(self) -> tuple[int, int]:
        """(this step's number, how many) for "Step 2 of 6"."""
        step = self.current()
        return (KEYS.index(step.key) + 1 if step else len(KEYS)), len(KEYS)

    def seconds_to_first_task(self) -> float | None:
        """From the welcome to the first task done, measured here."""
        start, task = self.state.get("started"), self.state.get("done", {}).get("task")
        return round(task - start, 1) if start and task else None
