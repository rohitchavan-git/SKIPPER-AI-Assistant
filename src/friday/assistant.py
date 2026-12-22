"""One request, start to finish: instant answer or model, spoken as it streams.

    text ──► instant grammar ──match──► reply + commands (no model, ~1 ms)
               │ no match
               ▼
             model stream ──► ReplyParser ──► "say" sentences ──► Speaker (voice starts after sentence one)
                                         └──► "act" lines ──► gate ──► run ──► (result is spoken)
                                                   └── look / screen ──► screen agent (see screen/agent.py)
"""

from __future__ import annotations

import random
import time
from typing import Callable

from . import instant
from .actions import Actions
from .config import Config
from .console import Console
from .memory import Memory
from .persona import build_system_prompt
from .providers import Provider, ProviderError
from .reply import ReplyParser
from .speech.tts import Speaker


class Assistant:
    def __init__(self, cfg: Config, provider: Provider, speaker: Speaker, memory: Memory, out: Console) -> None:
        self.cfg = cfg
        self.provider = provider
        self.speaker = speaker
        self.memory = memory
        self.out = out
        self.actions = Actions(
            memory,
            say=self._say_later,
            log=out.act,
            title=cfg.title,
            enabled=cfg.actions,
            dry_run=cfg.dry_run,
        )
        self.history: list[dict] = []
        # Asked before risky screen actions; the command line replaces it. Default: no.
        self.confirm: Callable[[str], bool] = lambda question: False
        self._agent = None

    # ---- the screen -------------------------------------------------------

    def screen_agent(self):
        if self._agent is None:
            from .screen.agent import build_agent

            self._agent = build_agent(self.cfg, self.provider, say=self.say, log=self.out.act,
                                      confirm=self._confirm, run_command=self.actions.run,
                                      instructions=self.memory.instructions())
        return self._agent

    def screen_agent_mode(self, look: bool = False) -> str:
        from .screen.agent import control_mode

        return control_mode(self.cfg, look)

    def _confirm(self, question: str) -> bool:
        self.out.end()
        self.say(question)
        self.out.end()
        self.speaker.wait()
        return bool(self.confirm(question))

    def on_screen(self, task: str, look: bool = False) -> str:
        """Hand a task (or a question about the screen) to the screen agent."""
        from .screen.capture import ScreenUnavailable

        task = task.strip() or ("What's on my screen?" if look else "")
        if not task:
            return "empty"
        self.out.end()
        try:
            agent = self.screen_agent()
        except (ScreenUnavailable, RuntimeError, OSError) as e:
            self.say(str(e))
            self.out.end()
            return "unavailable"
        result = agent.run(task, look=look)
        self.out.end()
        return result

    # ---- speaking ---------------------------------------------------------

    def say(self, text: str) -> None:
        self.out.her(text)
        self.speaker.say(text)

    def _say_later(self, text: str) -> None:
        """For things that finish later (timers): a line of its own."""
        self.out.end()
        self.say(text)
        self.out.end()

    def greeting(self) -> str:
        hour = time.localtime().tm_hour
        part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening"
        return random.choice([
            f"Good {part}, {self.cfg.title}. {self.cfg.name} online.",
            f"{self.cfg.name} here. What do you need, {self.cfg.title}?",
            f"Good {part}, {self.cfg.title}. All systems ready.",
        ])

    # ---- one request -----------------------------------------------------

    def handle(self, text: str) -> bool:
        """Answer one request (on screen or aloud). Returns False when the session should end."""
        text = text.strip()
        if not text:
            return True
        quick = instant.match(text, self.cfg.title, self.cfg.wake_word)
        if quick is not None:
            return self._handle_instant(text, quick)
        return self._handle_model(text)

    def _handle_instant(self, text: str, quick: instant.Instant) -> bool:
        if quick.stop:
            self.speaker.stop()
            return True
        if quick.reply:
            self.say(quick.reply)
        for line in quick.actions:
            result = self._run_line(line)
            if result:
                self.say(result)
                quick.reply = f"{quick.reply} {result}".strip()
        self.out.end()
        reply = quick.reply + "".join(f"\n>> {a}" for a in quick.actions)
        self._remember_turn(text, reply or "(done)")
        return not quick.exit

    def _handle_model(self, text: str) -> bool:
        system = build_system_prompt(self.cfg, self.memory.facts(), instructions=self.memory.instructions())
        messages = self.history + [{"role": "user", "content": text}]
        parser = ReplyParser()
        raw: list[str] = []
        try:
            for delta in self.provider.stream(system, messages):
                raw.append(delta)
                self._dispatch(parser.feed(delta))
            self._dispatch(parser.flush())
        except ProviderError as e:
            self.out.end()
            self.out.error(str(e))
            self.say(f"Sorry {self.cfg.title}, I can't reach my brain right now.")
            self.out.end()
            return True
        except KeyboardInterrupt:
            self.speaker.stop()
            self.out.end()
            self.out.info("(interrupted)")
            raw.append(" [interrupted]")
        self.out.end()
        reply = "".join(raw).strip()
        if reply:
            self._remember_turn(text, reply)
        return True

    def _dispatch(self, items: list[tuple[str, str]]) -> None:
        for kind, value in items:
            if kind == "say":
                self.say(value)
            else:
                result = self._run_line(value)
                if result:
                    self.say(result)

    def _run_line(self, line: str) -> str | None:
        verb, _, arg = " ".join(line.strip().removeprefix(">>").split()).partition(" ")
        if verb.lower() in {"look", "screen"}:
            if not self.cfg.actions:
                return None
            self.on_screen(arg, look=verb.lower() == "look")
            return None
        return self.actions.run(line)

    def _remember_turn(self, user: str, assistant: str) -> None:
        self.history += [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]
        keep = max(1, self.cfg.history_turns) * 2
        if len(self.history) > keep:
            self.history = self.history[-keep:]
