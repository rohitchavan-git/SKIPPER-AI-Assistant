"""One request, start to finish: instant answer or model, spoken as it streams.

    text ──► "open <app> and ..." ──► open it, then straight to the screen agent (no model call to decide)
               │ no
               ▼
             instant grammar ──match──► reply + commands (no model, ~1 ms)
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
from .languages import guess_language, phrase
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
        # Told when the screen agent starts (True) and ends (False): the panel steps out of the way.
        self.on_screen_change: Callable[[bool], None] | None = None
        self.screen_mode = ""  # of the screen task starting now (guide, look, live, full...), for the panel
        self._agent = None
        self.keyboard = None  # the panel's bar, when there is one (see screen/hands.py)
        self.apps: dict[str, str] | None = None  # installed apps, for "open <app>" (None: look on this Mac)
        self.app_wait_s = 3.0  # after opening an app, how long to wait for it to come to the front

    # ---- the screen -------------------------------------------------------

    def screen_agent(self):
        if self._agent is None:
            from .screen.agent import build_agent

            self._agent = build_agent(self.cfg, self.provider, say=self.say, log=self.out.act,
                                      confirm=self._confirm, run_command=self.actions.run,
                                      instructions=self.memory.instructions())
            hands = getattr(self._agent, "hands", None)
            if self.keyboard is not None and hasattr(hands, "keyboard"):
                hands.keyboard = self.keyboard  # the panel's bar: you can type to her while she works
        return self._agent

    def tell_screen(self, text: str) -> bool:
        """Something you typed while she works on screen: she reads it before her next step.
        False when she isn't working on screen right now."""
        agent = self._agent
        return bool(agent is not None and agent.tell(text))

    def stop_screen(self, reason: str = "", quietly: bool = False) -> None:
        """Stop what she is doing on screen, from another thread (a spoken "stop", a new task)."""
        agent = self._agent
        if agent is not None:
            agent.stop_by(reason, quietly)

    def screen_agent_mode(self, look: bool = False) -> str:
        from .screen.agent import control_mode

        return control_mode(self.cfg, look)

    def _confirm(self, question: str) -> bool:
        self.out.end()
        self.say(question)
        self.out.end()
        self.speaker.wait()
        return bool(self.confirm(question))

    def on_screen(self, task: str, look: bool = False, outside: str = "") -> str:
        """Hand a task (or a question about the screen) to the screen agent. `outside`: the program that
        sent it over the bridge (Claude Code): she treats the task as something she read, not your words."""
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
        self.screen_mode = self.screen_agent_mode(look)
        if self.on_screen_change:
            self.on_screen_change(True)
        agent.outside = outside
        try:
            result = agent.run(task, look=look)
            if look and result == "needs hands" and self.screen_agent_mode(False) not in {"look", "off"}:
                # The answer takes a click or a scroll first: do it as a task, at your control level
                self.screen_mode = self.screen_agent_mode(False)
                result = agent.run(task, look=False)
        finally:
            agent.outside = ""
            if self.on_screen_change:
                self.on_screen_change(False)
        self.out.end()
        if outside:  # so "Friday, undo that" knows what "that" was
            self._remember_turn(f"({outside} asked you) {task}", f">> {'look' if look else 'screen'} {task}\n({result})")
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
        """In the language you chose (English when it's on auto: she doesn't know yet)."""
        hour = time.localtime().tm_hour
        part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening"
        lang = self.cfg.language or "en"
        return phrase(random.choice(["greet_1", "greet_2", "greet_3"]), lang, hello=phrase(f"hello_{part}", lang),
                      title=self.cfg.title, name=self.cfg.name)

    # ---- one request -----------------------------------------------------

    def handle(self, text: str, language: str = "", opened: str = "") -> bool:
        """Answer one request (on screen or aloud). Returns False when the session should end.

        `language` is what speech-to-text heard (mr, hi ...), so the reply comes back in it.
        `opened`: the app she already opened while you were still talking."""
        text = text.strip()
        if not text:
            return True
        start = self.opening(text)
        if start is not None:
            return self._handle_opening(text, start, language, opened)
        quick = instant.match(text, self.cfg.title, self.cfg.wake_word)
        if quick is not None:
            return self._handle_instant(text, quick)
        return self._handle_model(text, language)

    def opening(self, text: str, complete: bool = True):
        """The installed app `text` starts by asking her to open (opening.Opening), or None."""
        if not self.cfg.actions:
            return None
        from .opening import find_opening

        try:
            return find_opening(text, self.cfg.wake_word, complete=complete, apps=self.apps)
        except Exception:  # never let this get in the way of an ordinary request
            return None

    def _handle_opening(self, text: str, start, language: str, opened: str) -> bool:
        """ "open Notes and start a note called Groceries": open Notes (unless that happened while
        you talked) and go straight to the screen work. The model isn't asked what to do first:
        that saves a whole round trip (about 4 s with ChatGPT)."""
        lang = language or guess_language(text)
        reply = phrase("opening", lang, app=start.app)
        self.say(reply)
        if opened != start.app:
            problem = self.actions.run(f"open_app {start.app}")
            if problem:  # it couldn't be opened: say so, and do nothing else
                self.say(problem)
                self.out.end()
                self._remember_turn(text, f"{reply} {problem}")
                return True
        self.out.end()
        if not start.rest:
            self._remember_turn(text, f"{reply}\n>> open_app {start.app}")
            return True
        if self.screen_agent_mode() == "off":  # she can't use the screen: the model decides the rest
            return self._handle_model(text, language)
        self._wait_for_app(start.app)
        self.on_screen(text)
        self._remember_turn(text, f"{reply}\n>> screen {text}")
        return True

    def _wait_for_app(self, app: str) -> None:
        """Until the app just opened is in front, so her first look shows it (at most app_wait_s)."""
        if not self.app_wait_s or self.cfg.dry_run:
            return
        try:
            from .screen import macos
            from .screen.agent import same_app

            if not macos.IS_MAC:
                return
            deadline = time.monotonic() + self.app_wait_s
            while time.monotonic() < deadline and not same_app(macos.front_app(), app):
                time.sleep(0.1)
        except Exception:
            return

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

    def _handle_model(self, text: str, language: str = "") -> bool:
        system = build_system_prompt(self.cfg, self.memory.facts(), instructions=self.memory.instructions(),
                                     heard=language)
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
            self.say(phrase("no_brain", language or guess_language(text), title=self.cfg.title))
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
