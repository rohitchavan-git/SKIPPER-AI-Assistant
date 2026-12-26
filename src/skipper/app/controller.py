"""What the panel does, apart from drawing it: requests typed or spoken, Stop, questions,
settings. It runs each request in a worker thread and tells the view what to show.

    view (main thread)  ──submit / listen / stop / answer──►  Controller  ──►  Assistant (worker)
        ▲                                                                       │
        └──── state, your words, his sentences, notes, mic level, Yes/No ◄──────┘

States: idle, listening, thinking, acting (he is using your apps), asking (Yes/No shown).

A task can also come from Claude Code, over the bridge (bridge.py, Controller.bridge): it runs like
one you typed, but only you answer his questions, he treats it as something he read, and it is off
until you turn on "Claude Code can ask him".

While you talk, what you have said so far is read at your pauses (speech/live.py): your words appear as
you speak, and when you start with "open Notes ..." (in any of his languages) Notes opens before you
finish. Only opening an app is done early; the rest waits for your whole sentence.

While he acts, his ears are on (speech/ears.py): "stop" stops him, "Rohit, ..." gives him a new task,
and his questions can be answered by voice. Only once the microphone has worked in the panel, so
macOS never asks for it in the middle of his clicking.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import replace
from datetime import datetime
from typing import Callable, Protocol

from ..checklist import short
from ..circle import follow_pointer, named_inside
from ..config import Config
from ..console import Console
from ..languages import answer_language, heard_style, is_carry_on, is_pause, is_stop, phrase, says_instead, yes_or_no
from ..screen.safety import click_only, money_risk
from ..speech.patience import hear_out, join, patient
from ..suggest import SHOW_S, Suggestions
from ..wake import find_wake

SILENT_DB = -90.0  # quieter than any room: the microphone is off, muted or a device without sound
LISTEN_FOR_S = 10.0  # how long to wait for you to start talking
_READY = "\u2713 prepared"  # a card for what he prepared, not a next step (no kind of suggestion looks like this)
ASK_TIMEOUT_S = 120.0  # an unanswered question counts as no


class View(Protocol):
    def set_state(self, state: str) -> None: ...
    def you(self, text: str) -> None: ...  # what you typed or said
    def her(self, sentence: str) -> None: ...  # one sentence of his reply
    def note(self, text: str) -> None: ...  # what he is doing, and problems
    def level(self, value: float) -> None: ...  # the microphone, 0..1
    # optional: def hearing(self, text: str) -> None  # your words so far, while you are still talking
    def ask(self, question: str) -> None: ...  # show Yes and No; the answer comes back through answer()
    def release_focus(self) -> None: ...  # he is about to use your apps: give the keyboard back
    # optional: def progress(self, text: str) -> None  # one line that changes in place: a download
    # optional: def suggest(self, text: str) -> None  # a next step's card (#16), "" takes it away; its buttons
    #           call Controller.next_step("do" | "not now" | "never")
    # optional: def ready(self, text: str) -> None  # what he prepared in the background: the same card, with Show
    #           and Not now (next_step "do" and "not now"); def show_text(self, title, text): its own window
    # optional: in_bar(), take_back(), give_back(): you type to him while he works (screen/hands.py)


def answers_aloud(cfg: Config, text: str, said: bool) -> bool:
    """Settings > Responses: Automatic answers aloud when you speak, and on screen only when you type, unless you
    ask to have it read out."""
    from ..instant import asks_aloud, asks_rest

    how = (cfg.responses or "automatic").lower()
    if how == "silent":
        return False
    return how == "spoken" or said or asks_aloud(text) or asks_rest(text, cfg.wake_word)


class PanelConsole(Console):
    """The assistant's output, sent to the panel instead of a terminal."""

    def __init__(self, view: View, live: Callable[[], bool], log: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.view, self.live, self.log = view, live, log
        self.tap: Callable[[str, str], None] | None = None  # a bridge task: what he says and does, for the program

    def _to(self, show: Callable[[str], None], text: str, tag: str) -> None:
        if self.log:
            self.log(f"{tag} {text}")
        if self.tap is not None:
            self.tap(tag, text)
        if self.live():
            show(text)

    def you(self, text: str) -> None:
        self._to(self.view.you, text, "you:")

    def her(self, sentence: str) -> None:
        self._to(self.view.her, sentence, "skipper:")

    def act(self, text: str) -> None:
        self._to(self.view.note, text, "  ⚙")

    def info(self, text: str) -> None:
        self._to(self.view.note, text, "  ·")

    warn = error = info

    def end(self) -> None:
        pass


class Controller:
    def __init__(self, cfg: Config, view: View, make_assistant: Callable | None = None,
                 make_stt: Callable | None = None, make_mic: Callable | None = None,
                 save: Callable[[dict[str, str]], None] | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.cfg = cfg
        self.view = view
        self._make_assistant = make_assistant or default_assistant
        self._make_stt = make_stt
        self._make_mic = make_mic
        self._save = save
        self.log = log
        self.state = "idle"
        self._assistant = None
        self._stt = None
        self._stt_lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._quiet = threading.Event()  # set by Stop: drop what the stopped request still says
        self._stop_listening = threading.Event()
        self._trail = None  # where the pointer goes while you talk: a circle is "this" (Q17)
        self._answer: list[bool] = []
        self._answered = threading.Event()
        self._ears = None  # listening while he acts
        self._wake = None  # listening for the wake word, any time (wake_watch.py)
        self.mic_access: Callable[[], bool | None] = lambda: True  # run.py: does macOS let him hear you?
        self.on_mic_blocked = None  # () -> None, run.py: opens the Microphone page of System Settings
        self._waiting_for_you = False  # you said only his name: he waits for the request
        self._ears_mic = None
        self._pending: tuple[str, str] | None = None  # a new task said while he worked: (words, language)
        self._pending_said = False  # you said it, rather than typed it
        self._question = ""  # what he is asking now
        self._console: PanelConsole | None = None
        self._bridge_task = ""  # the task running now, when a program sent it over the bridge
        self._bridge_lock = threading.Lock()
        self.on_control = None  # SKIPPER.app: called with the new control level when you change it
        self.suggestions = Suggestions(cfg.home)  # help at the right moment (#16)
        self._next: tuple[str, str] | None = None  # the card up now: (kind, request)
        self._next_timer: threading.Timer | None = None
        self._ready: list = []  # prepared in the background while he was busy: the card comes when he's done

    # ---- state ------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def _set(self, state: str) -> None:
        self.state = state
        self.view.set_state(state)

    def _start(self, work: Callable[[], None], suggest: bool = True) -> bool:
        """`suggest`: a next step may be offered when it ends (#16): not for a routine or Claude Code's task."""
        if self.busy:
            return False
        self._withdraw_next()  # a new task: you've moved on from the card
        self._quiet.clear()
        self._stop_listening.clear()

        def run() -> None:
            job: Callable[[], None] | None = work
            try:
                while job is not None:
                    try:
                        job()
                    except Exception as e:  # never leave the panel stuck on "thinking"
                        if self.log:
                            self.log(f"error: {type(e).__name__}: {e}")
                        self.view.note(f"Something went wrong: {e}")
                    job = self._next_job()
            finally:
                self._close_ears()
                aloud = getattr(self._assistant, "aloud", None)
                if aloud is not None:
                    aloud(True)  # what comes later by itself (a timer that's up) isn't an answer to something typed
                self._set("idle")
                if not self._offer_ready():
                    self._offer_next(suggest)

        self._worker = threading.Thread(target=run, name="skipper-request", daemon=True)
        self._worker.start()
        return True

    def wait(self, timeout: float | None = None) -> None:
        """For tests and quitting: until the request running now has finished."""
        if self._worker is not None:
            self._worker.join(timeout)

    # ---- the assistant -------------------------------------------------------------

    on_event = None  # (step key) -> None: something the first run waits for happened (app/run.py, Q9)

    def activity(self):
        """What the Activity window shows (#11): now, coming up, and today's finished tasks."""
        from ..activity import STATES, Activity, Now, coming_up, finished

        assistant = self.assistant()
        journal = getattr(assistant, "journal", None)
        doing = getattr(assistant, "doing", None)
        now = None
        if self.busy:
            steps = tuple(s.what for s in journal.steps(since=doing.t) if s.task == doing.id) \
                if journal is not None and doing is not None else ()
            now = Now(doing.text if doing is not None else "", doing.by if doing is not None else "",
                      STATES.get(self.state, "Working"),
                      time.strftime("%H:%M", time.localtime(doing.t)) if doing is not None else "", steps)
        timers = getattr(getattr(assistant, "actions", None), "running_timers", list)()
        pending = self._pending
        return Activity(now, tuple(coming_up(self.cfg.home, timers, pending[0] if pending else "",
                                             prepared=self._prepared_items())),
                        tuple(finished(journal, running=doing.id if doing is not None else ""))
                        if journal is not None else ())

    def _prepared_items(self) -> list:
        preparer = getattr(self._assistant, "preparer", None)
        return [*preparer.going(), *preparer.ready()] if preparer is not None else []

    def stop_waiting(self, kind: str, key: str) -> bool:
        """Cancel (a timer, the request waiting behind this one, work in the background), Pause and Resume (a
        routine), or Show (what he prepared)."""
        from ..routines import Routines

        if kind == "next":
            waiting, self._pending = self._pending, None
            return waiting is not None
        if kind == "preparing":
            return self.assistant().preparer.cancel(key)
        if kind == "prepared":
            return self.show_prepared(key)
        if kind == "timer":
            return self.assistant().actions.cancel_timer(key)
        routines = Routines(self.cfg.home)
        r = next((r for r in routines.all() if r.id == key), None)
        if r is None:
            return False
        return (routines.resume if r.paused else routines.pause)(key) is not None

    def undo_step(self, step_id: str) -> str:
        """The window's Undo button: take back that step. Returns what to show (his usual words)."""
        from ..languages import PHRASES, phrase

        assistant = self.assistant()
        journal = getattr(assistant, "journal", None)
        lang = "en" if (self.cfg.reply_language or "en") in {"en", "same"} else self.cfg.reply_language
        step = next((s for s in (journal.today() if journal is not None else []) if s.id == step_id), None)
        if step is None or step.id in journal.undone():
            return phrase("nothing_to_undo", lang, title=self.cfg.title)
        ok, why = assistant.actions.undo(step)
        key = "undid" if ok else f"cant_undo_{why}"
        return phrase(key if key in PHRASES else "cant_undo_other", lang, what=step.what)

    def assistant(self):
        if self._assistant is None:
            console = self._console = PanelConsole(self.view, lambda: not self._quiet.is_set(), self.log)
            self._assistant = self._make_assistant(self.cfg, console)
            self._assistant.confirm = self._ask
            self._assistant.show_activity = getattr(self.view, "show_activity", None)  # "show me your activity" (#11)
            self._assistant.set_mode = lambda name: self.update("mode", name)  # "study mode" is saved like Settings (#24)
            self._assistant.show_text = getattr(self.view, "show_text", None)  # what he prepared, in its window (#16)
            if getattr(self._assistant, "preparer", None) is not None:
                self._assistant.preparer.on_done = self._prepared
            self._assistant.panel = True  # his replies are shown, so long ones needn't all be read out (#14)
            self._assistant.answer = self.answer  # a click on the card at the button (Q11)
            if hasattr(self.view, "in_bar"):
                self._assistant.keyboard = self.view
            self._assistant.on_screen_change = self._on_screen
            self._assistant.on_turn = self._on_turn
        return self._assistant

    def _on_screen(self, active: bool) -> None:
        if not active and self.on_event is not None:
            self.on_event("task")  # the first run's task step (Q9)
        if active:
            self.view.release_focus()  # keys he presses (or you, following his steps) go to your app
            self._start_ears()
            showing = getattr(self._assistant, "screen_mode", "") in {"guide", "look"}
            self._set("guiding" if showing else "acting")  # guiding: he points, you click
        else:
            self._close_ears()
            if self.state in {"acting", "guiding"}:
                self._set("thinking")

    def _on_turn(self, kind: str, n: int = 0) -> None:
        """You took over, or said wait (screen/agent.py _your_turn): "waiting" and "yours" show Your turn with
        Carry on and Stop; "counting" shows the countdown before he goes on by himself; "back": he's working."""
        progress = getattr(self.view, "progress", None)  # optional on a view
        if kind in {"waiting", "yours"}:
            self._set("paused")
        elif kind == "counting" and progress is not None:
            progress("\u23f1 " + phrase("carrying_on_in", self._lang(), n=n) if n else "")
        elif kind == "back":
            if progress is not None:
                progress("")
            showing = getattr(self._assistant, "screen_mode", "") in {"guide", "look"}
            self._set("guiding" if showing else "acting")

    def pause(self) -> bool:
        """"wait", "hold on", "ruko", "थांबा": he lets go until you say carry on. False when nothing is running
        that can wait (then the word works as stop)."""
        pause = getattr(self._assistant, "pause_screen", None)
        return bool(pause is not None and pause())

    def carry_on(self) -> bool:
        """The Carry on button, Return, or "carry on"."""
        go = getattr(self._assistant, "carry_on_screen", None)
        return bool(go is not None and go())

    def choose(self, words: str) -> bool:
        """"The red one", "two", said while his numbered badges are up. False when it picks none of them."""
        pick = getattr(self._assistant, "choose_on_screen", None)
        return bool(pick is not None and pick(words))

    # ---- work in the background (#16) ------------------------------------------------------

    def prepare(self, request: str, by: str = "") -> bool:
        """Have him prepare something while you go on: he only reads. False when too much waits already."""
        return self.assistant().prepare(request, by) is not None

    def run_routine(self, request: str) -> bool:
        """A routine's request: in the background when it starts with "prepare:", else as if you'd typed it."""
        from ..prepare import for_background

        quiet = for_background(request)
        if quiet:
            return self.prepare(quiet, "a routine")
        return self.submit(request, suggest=False, by="a routine")

    def _prepared(self, item) -> None:
        """It's ready (from the thread that prepared it): the card now, or once he's done with the task running."""
        if item.state != "ready":
            self.view.note(phrase("prepare_failed", self._reply_lang(item.request), what=short(item.request, 60),
                                  why=item.text))
            return
        self._ready.append(item)
        if not self.busy:
            self._offer_ready()

    def _reply_lang(self, text: str = "") -> str:
        return answer_language(self.cfg.reply_language, self.cfg.language, text) or "en"

    def _offer_ready(self) -> bool:
        """A card for what he prepared last. The others wait in Activity."""
        waiting, self._ready = [p for p in self._ready if p.state == "ready"], []
        show = getattr(self.view, "ready", None)
        if not waiting or show is None:
            return False
        item = waiting[-1]
        self._withdraw_next()
        text = phrase("prepared_ready", self._reply_lang(item.request), what=short(item.request, 60))
        self._put_up((_READY, item.id), lambda: show(text))
        return True

    def show_prepared(self, key: str = "") -> bool:
        """The card's or Activity's Show."""
        return self._start(lambda: (self._set("thinking"), self.assistant().show_prepared(key)), suggest=False)

    # ---- help at the right moment (#16) ---------------------------------------------------

    def _offer_next(self, suggest: bool = True) -> None:
        """The task is over: the brain's next step, if it had one, as a card (suggest.py decides if it shows).
        Never after Stop, and never from a timer: only here, when a task ends."""
        a = self._assistant
        found = getattr(a, "next_step", None) if a is not None else None
        if a is not None and found is not None:
            a.next_step = None
        show = getattr(self.view, "suggest", None)
        if not suggest or not found or self._quiet.is_set() or show is None:
            return
        kind, request = found
        try:
            text, why = self.suggestions.offer(kind, request, getattr(self.cfg, "suggest", "some"), datetime.now())
        except Exception as e:  # a help: never a reason for the panel to stop working
            text, why = "", f"{type(e).__name__}: {e}"
        if not text:
            if self.log:
                self.log(f"next step not shown ({why}): {request}")
            return
        if self.log:
            self.log(f"next step offered ({kind}): {text}")
        self._put_up((kind, text), lambda: show(text))

    def _put_up(self, card: tuple[str, str], show: Callable[[], None]) -> None:
        self._next = card
        show()
        timer = self._next_timer = threading.Timer(SHOW_S, lambda: self._next is card and self._withdraw_next())
        timer.daemon = True
        timer.start()

    def _withdraw_next(self) -> None:
        """The card goes: answered, a new task started, or nobody answered in SHOW_S (that's neither yes nor no)."""
        timer, self._next_timer = self._next_timer, None
        if timer is not None:
            timer.cancel()
        if self._next is None:
            return
        self._next = None
        show = getattr(self.view, "suggest", None)
        if show is not None:
            show("")

    def next_step(self, choice: str) -> bool:
        """The card's buttons: "do" sends its request as if you'd typed it (every usual question still comes),
        "not now" (three in a row rest that kind for a week) and "never" (that kind is off for good)."""
        card = self._next
        if card is None:
            return False
        kind, text = card
        self._withdraw_next()
        if kind == _READY:  # what he prepared: Show, or later from Activity
            if choice == "do":
                self.wait(2.0)
                return self.show_prepared(text)
            return True
        try:
            if self.suggestions.answer(kind, choice, datetime.now()) and self.log:
                self.log(f"next steps of kind {kind}: {'off' if choice == 'never' else 'resting for a week'}")
        except Exception as e:
            if self.log:
                self.log(f"next step: {type(e).__name__}: {e}")
        if choice != "do":
            return True
        self.wait(2.0)  # the task that offered it may still be closing
        return self.submit(text)

    # ---- the wake word, any time (Settings > Listen for the wake word) ---------------------

    def listen_for_name(self) -> None:
        """Start or stop listening for the wake word, as Settings says."""
        on = (self.cfg.hands_free or "off").lower() == "on"
        if not on:
            watch, self._wake = self._wake, None
            if watch is not None:
                watch.close()
            return
        if self._wake is None:
            from .wake_watch import WakeWatch

            self._wake = WakeWatch(self.cfg, lambda level: self._open_mic(self._wake_level(level)),
                                   self.stt, self._not_now, self._called_with, on_called=self._called,
                                   stop_waiting=self._stop_listening.is_set, note=self.view.note, log=self.log,
                                   on_working=self._mic_works)
        self._wake.start()  # again, if it had ended (his ears were a service's)

    def _open_mic(self, on_level: Callable[[float], None]):
        """The microphone, once macOS allows it. MicUnavailable says what to do."""
        from ..speech.mic import MicUnavailable

        allowed = self.mic_access()
        if allowed is None:
            raise MicUnavailable("macOS is still asking whether I may use the microphone. Click Allow, then try again.")
        if not allowed:
            raise MicUnavailable("macOS isn't letting me use the microphone. In System Settings > Privacy & Security > "
                                 "Microphone, turn SKIPPER on, then try again.")
        return (self._make_mic or default_mic)(on_level)

    def _heard_nothing(self, mic) -> str:
        """What to say when nothing came, and why, when the microphone's own level tells."""
        peak = getattr(mic, "peak_db", None)
        if peak is None:
            return "I didn't hear anything."
        from ..speech.mic import input_device_name

        name = input_device_name() or "the microphone"
        if self.log:
            self.log(f"heard nothing: {name}, loudest {peak:.0f} dB, needed {mic.vad.threshold():.0f} dB")
        where = "Choose your microphone in System Settings > Sound > Input."
        if peak < SILENT_DB:
            return f"No sound at all came from {name}. {where}"
        if peak < mic.vad.threshold():
            return f"I heard only something very quiet from {name}. Talk closer to it, or raise its input volume. {where}"
        return "I didn't hear anything."

    def _wake_level(self, heard: Callable[[float], None]) -> Callable[[float], None]:
        def level(value: float) -> None:
            heard(value)
            if self._waiting_for_you:
                self.view.level(value)

        return level

    def _mic_works(self) -> None:
        try:
            self.mic_marker().touch()
        except OSError:
            pass

    def _not_now(self) -> bool:
        """Not while he's busy, asking, or talking: he'd hear himself."""
        speaker = getattr(self._assistant, "speaker", None)
        return (self.busy or bool(getattr(speaker, "busy", False))
                or time.monotonic() - getattr(speaker, "last_spoke", float("-inf")) < 0.4)

    def _called(self, on: bool) -> None:
        """You said only his name: the panel comes up listening, and goes back if you say nothing."""
        self._waiting_for_you = on
        if on:
            self._stop_listening.clear()
            self._come_up()
            self._set("listening")
        else:
            self.view.level(0.0)
            if not self.busy:
                self._set("idle")

    def _come_up(self) -> None:
        called = getattr(self.view, "called", None)
        if called is not None:
            called()

    def _called_with(self, request: str, language: str) -> None:
        """"Rohit, open Notes", said with nothing pressed."""
        def work() -> None:
            self._set("thinking")
            self.view.you(request)
            if self.log:
                self.log(f"you (called him, {language or '?'}): {request}")
            self._voice_for(request, True).handle(request, heard_style(language, request))

        if self._start(work):
            self._come_up()

    # ---- his ears, while he acts --------------------------------------------------------

    def mic_marker(self):
        from .bundle import in_app

        return self.cfg.home / ("mic-ok-app" if in_app() else "mic-ok")

    def _start_ears(self) -> None:
        from ..speech.ears import Ears, ears_languages
        from ..speech.mic import MicUnavailable

        if self._ears is not None or (self.cfg.listen_while_working or "on").lower() != "on":
            return
        if not self.mic_marker().exists():  # the microphone hasn't worked here yet: macOS might ask now
            return
        try:
            mic = (self._make_mic or default_mic)(lambda value: None)
            mic.start()
        except MicUnavailable as e:
            if self.log:
                self.log(f"ears: {e}")
            return
        speaker = self.assistant().speaker
        ears = Ears(mic, self.stt(), self.cfg.wake_word, on_stop=self._voice_stop, on_redirect=self._redirect,
                    on_pause=self.pause, on_carry_on=self.carry_on,
                    on_choice=self.choose,
                    on_answer=self.answer, log=self.log, languages=ears_languages(self.cfg.language),
                    quiet=lambda: bool(getattr(speaker, "busy", False))
                    or time.monotonic() - getattr(speaker, "last_spoke", 0.0) < 0.4,
                    on_refused_yes=lambda: self.view.note(phrase("click_yes_to_pay", self._lang())),
                    on_unsure_yes=lambda: self.view.note(phrase("click_yes_unsure", self._lang())))
        self._ears, self._ears_mic = ears, mic
        self.view.voice = True
        ears.start()

    def _close_ears(self) -> None:
        ears, mic = self._ears, self._ears_mic
        self._ears = self._ears_mic = None
        self.view.voice = False
        if ears is not None:
            ears.close()
        if mic is not None:
            mic.stop()

    def _lang(self) -> str:
        agent = getattr(self._assistant, "_agent", None)
        return getattr(agent, "lang", "") or "en"

    def _voice_stop(self) -> None:
        """You said "stop" (or his name) while he worked."""
        a = self._assistant
        if a is not None:
            a.stop_screen("you said stop")
            a.speaker.stop()
        self.answer(False)

    def _redirect(self, text: str, language: str) -> None:
        """You said "Rohit, ..." while he worked: stop, then do that instead."""
        if self._shows_activity(text):
            return
        self._pending, self._pending_said = (text, language), True
        if self._assistant is not None:
            self._assistant.stop_screen(quietly=True)
        self.answer(False)

    def _voice_for(self, text: str, said: bool):
        """The assistant, set to answer this request aloud or on screen only, as Siri does (Settings > Responses)."""
        assistant = self.assistant()
        aloud = getattr(assistant, "aloud", None)
        if aloud is not None:
            aloud(answers_aloud(self.cfg, text, said))
        return assistant

    @property
    def talking(self) -> bool:
        """His voice is coming out now (the orb moves with it)."""
        return bool(getattr(getattr(self._assistant, "speaker", None), "busy", False))

    def _shows_activity(self, text: str) -> bool:
        """"Show me your activity" while he works: open the window and let him go on. Never stops the task or
        answers his question."""
        from ..instant import asks_activity

        show = getattr(self._assistant, "show_activity", None)
        if show is None or not asks_activity(text, self.cfg.wake_word):
            return False
        show()
        return True

    def _next_job(self) -> Callable[[], None] | None:
        pending, self._pending = self._pending, None
        agent = getattr(self._assistant, "_agent", None)
        unread = agent.take_told() if agent is not None and hasattr(agent, "take_told") else []
        if pending is None and unread:  # you typed while he finished: that's the next request
            text = " ".join(t.rstrip(".") + "." for t in unread)
            pending, self._pending_said = (text, heard_style("", text)), False
        if pending is None or self._quiet.is_set():
            return None
        text, language = pending
        said = self._pending_said

        def job() -> None:
            self._set("thinking")
            self.view.you(text)
            if self.log:
                self.log(f"you (while he worked): {text}")
            self._voice_for(text, said).handle(text, language)

        return job

    def _ask(self, question: str) -> bool:
        if self._quiet.is_set():
            return False
        before = self.state
        self._answer.clear()
        self._answered.clear()
        ears = self._ears
        if ears is not None:  # a spoken no always counts; a spoken yes, unless it spends money or can't be undone
            ears.expect(True, accept_yes=not click_only(question))
        self._question = question
        self._set("asking")
        self.view.ask(question)
        self._answered.wait(ASK_TIMEOUT_S)
        if ears is not None:
            ears.expect(False)
        yes = bool(self._answer and self._answer[0]) and not self._quiet.is_set()
        if self.log:
            self.log(f"asked: {question} -> {'yes' if yes else 'no'}")
        self._set(before)
        if before == "acting":
            self.view.release_focus()  # you may have clicked Yes in the panel: his keys go to your app again
        return yes

    def answer(self, yes: bool) -> None:
        """Yes or No, from the panel's buttons."""
        self._answer[:] = [yes]
        self._answered.set()

    def esc_while_asking(self) -> None:
        """Esc, while he holds it as a hotkey (any thread): No, if he's asking you something. A second Esc
        within half a second still stops him (watch.py)."""
        if self.state == "asking":
            self.answer(False)

    # ---- requests ------------------------------------------------------------------

    def guided(self, text: str) -> bool:
        """A screen task in guide mode, whatever your level: he points, never clicks (the first run's task, Q9)."""
        if self.busy:
            return False

        def work() -> None:
            self._set("thinking")
            self.view.you(text)
            self.assistant().on_screen(text, mode="guide")

        return self._start(work)

    def _note_pointer(self) -> None:
        """What your pointer is on now, for "this" in the request that's starting (Q17)."""
        if not self.cfg.actions or self._assistant is None:
            return
        try:
            from ..selection import under_pointer

            self._assistant.pointed = under_pointer()
        except Exception:
            pass

    def _note_circle(self, trail) -> None:
        """What you circled with the pointer while you talked, for "this" and "these" (Q17)."""
        if trail is None or self._assistant is None:
            return
        area = trail.loop()
        self._assistant.circled = None if area is None else (area, named_inside(area))

    def submit(self, text: str, suggest: bool = True, by: str = "") -> bool:
        """A typed request. While he is busy, see typed_while_busy. False when empty. `suggest=False`: no
        next step offered after it (a routine: you may not be there). `by`: who asked, when it wasn't you."""
        text = " ".join(text.split())
        if not text:
            return False
        if self.busy:
            return self.typed_while_busy(text)

        def work() -> None:
            self._set("thinking")
            self.view.you(text)
            if self.log:
                self.log(f"you (typed): {text}")
            assistant = self._voice_for(text, False)
            assistant.asked_by = by
            try:
                assistant.handle(text, heard_style("", text))
            finally:
                assistant.asked_by = ""

        return self._start(work, suggest)

    def typed_while_busy(self, text: str) -> bool:
        """You typed while he works: "stop" stops him, "yes" or "no" answers his question, "Rohit, ..."
        is a new task instead, and anything else joins the task he is doing (or comes next)."""
        addressed, rest = find_wake(text, self.cfg.wake_word)
        words = rest if addressed else text
        lang = heard_style("", words) or self._lang()
        if self.log:
            self.log(f"you (typed, while he worked): {text}")
        if self._shows_activity(words):
            return True
        said = answer_language(self.cfg.reply_language, lang, words)  # his notes back to you
        if self.state == "asking":
            yes = yes_or_no(words) if words else None
            if yes is True and click_only(self._question):  # money, or what can't be taken back: the button
                self.view.note(phrase("click_yes_to_pay" if money_risk(self._question) else "click_yes", said))
                return True
            if yes is True or (yes is False and not says_instead(words)):
                self.answer(yes)
                return True
            # "no, the red one", or anything else: a no, and he reads what you typed before his next step
            if words and not addressed and (yes is False or not is_stop(words)):
                a = self._assistant
                told = a is not None and a.tell_screen(words)  # before the no, so his next step reads it
                self.answer(False)
                if told:
                    self.view.note(phrase("added", said, text=words))
                else:  # not a question about screen work: it's your next request
                    self._pending, self._pending_said = (words, lang), False
                return True
        if self.state == "paused":
            if not words or is_carry_on(words):
                self.carry_on()
                return True
            if is_pause(words):
                return True  # he's already waiting for you
            if not is_stop(words) and not addressed:  # "use the other account": he reads it, and goes on
                a = self._assistant
                if a is not None and a.tell_screen(words):
                    self.view.note(phrase("added", said, text=words))
                    self.carry_on()
                    return True
        if words and is_pause(words) and self.state in {"acting", "guiding"} and self.pause():
            return True
        if not words or is_stop(words):
            self.stop()  # the same as the Stop button
            return True
        if addressed:
            self._redirect(words, lang)
            return True
        a = self._assistant
        if a is not None and self.state in {"acting", "guiding"} and a.tell_screen(words):
            self.view.note(phrase("added", said, text=words))
            return True
        if self._pending is not None:  # two things typed while he thinks: both come next, in order
            words = f"{self._pending[0].rstrip('.')}. {words}"
        self._pending, self._pending_said = (words, lang), False
        self.view.note(phrase("next", said, text=words))
        return True

    def listen(self) -> bool:
        """The microphone button: hear one request, then answer it."""
        if self.on_event is not None:
            self.on_event("voice")
        return self._start(self._hear_and_answer)

    def stop_listening(self) -> None:
        """Clicking the waveform: that's all, answer what you heard so far."""
        self._stop_listening.set()

    def _hear_and_answer(self) -> None:
        from ..speech.mic import MicUnavailable

        self._set("listening")
        self._note_pointer()  # what your pointer is on as you start talking: maybe "this" (Q17)
        try:
            mic = self._open_mic(self.view.level)
        except MicUnavailable as e:
            self.view.note(str(e))
            if self.log:
                self.log(f"microphone: {e}")
            if self.on_mic_blocked is not None and self.mic_access() is False:
                self.on_mic_blocked()
            return
        opened: list[str] = []  # the app opened while you talked
        held: list[str] = []  # what you said before a pause he is waiting through (#14)
        live = None
        stt = self.stt()
        if (self.cfg.act_while_talking or "on").lower() == "on" and getattr(stt, "live_ok", False):
            from ..speech.live import LiveTranscriber

            live = LiveTranscriber(stt, mic.rate, lambda text, language, paused: self._heard_so_far(
                join("".join(held), text), paused, opened))
            mic.on_so_far = live.offer
        try:
            mic.start()
        except MicUnavailable as e:
            if live is not None:
                live.close()
            self.view.note(str(e))
            return
        self._trail = follow_pointer() if self.cfg.actions else None
        try:
            self._listen_and_answer(mic, stt, live, opened, held)
        finally:
            if self._trail is not None:
                self._trail.loop()  # you stopped him, or said nothing: stop following the pointer
            if live is not None:
                live.close()

    def _request_in(self, text: str) -> str:
        """What you said, without his name in front."""
        addressed, rest = find_wake(text, self.cfg.wake_word)
        return rest if addressed and rest else text

    def _heard_so_far(self, text: str, paused: bool, opened: list[str]) -> None:
        """A reading of what you have said so far: show it, and open the app you named."""
        if self._quiet.is_set() or self.state != "listening":
            return
        request = self._request_in(text)
        hearing = getattr(self.view, "hearing", None)
        if hearing is not None:
            hearing(request)
        if opened:
            return
        assistant = self.assistant()
        start = assistant.opening(request, complete=paused)
        if start is None:
            return
        opened.append(start.app)
        if self.log:
            self.log(f"opening {start.app} while you talk: {request}")
        if assistant.actions.run(f"open_app {start.app}"):  # it didn't open: it's tried again (and explained) at the end
            opened.clear()

    def _listen_and_answer(self, mic, stt, live, opened: list[str], held: list[str]) -> None:
        def read(audio: bytes) -> tuple[str, str]:
            if live is not None:  # usually already read, at the pause after your last word
                text, language = live.final(audio, getattr(audio, "spoken_ms", getattr(mic.vad, "spoken_ms", 0.0)))
            else:
                text, language = stt.transcribe(audio, mic.rate), getattr(stt, "last_language", "") or ""
            return text.strip(), language

        def go_on(text: str) -> None:  # he's waiting for the rest: what he has so far stays in the bar
            held[:] = [text]
            hearing = getattr(self.view, "hearing", None)
            if hearing is not None:
                hearing(self._request_in(text))

        pcm = None
        text = language = ""
        try:
            mic.unmute()
            started = time.monotonic()
            while pcm is None:
                pcm = mic.get(timeout=0.1)
                if self._quiet.is_set():
                    if self.log:
                        self.log("listening: stopped before you finished")
                    return
                if self._stop_listening.is_set():
                    break
                if pcm is None and not mic.vad.active and time.monotonic() - started > LISTEN_FOR_S:
                    break
            if pcm is not None and patient(self.cfg):  # the microphone stays on: you may only be pausing (#14)
                text, language = hear_out(
                    mic, read, pcm, request=self._request_in, on_piece=go_on,
                    stopped=lambda: self._quiet.is_set() or self._stop_listening.is_set())
        finally:
            mic.stop()
            self.view.level(0.0)
        trail, self._trail = self._trail, None
        self._note_circle(trail)
        if self._quiet.is_set():
            return
        if self._stop_listening.is_set() and (pcm is None or patient(self.cfg)):  # what you were still saying
            for more in (mic.get(timeout=0) if pcm is not None else None, mic.take()):
                if more and pcm is None:
                    pcm = more
                elif more:
                    text = join(text, read(more)[0])
        if not pcm:
            self.view.note(self._heard_nothing(mic))
            return
        self._set("thinking")
        if not text:
            text, language = read(pcm)
        if not text or self._quiet.is_set():
            if not text:
                self.view.note("I couldn't make out any words.")
                if self.log:
                    self.log(f"listening: no words in what was heard (loudest {getattr(mic, 'peak_db', 0.0):.0f} dB)")
            return
        try:
            self.mic_marker().touch()  # the microphone works here: his ears may listen while he acts
        except OSError:
            pass
        request = self._request_in(text)
        self.view.you(request)
        if opened:
            self.view.note(f"Opened {opened[0]} while you were talking")
        if self.log:
            self.log(f"you (said, {language or '?'}): {request}")
        self._voice_for(request, True).handle(request, heard_style(language, request), opened=opened[0] if opened else "")

    def stop(self) -> None:
        """The Stop button (or Esc): stop listening, talking and acting, and drop the rest of the reply."""
        self._quiet.set()
        self._stop_listening.set()
        self.answer(False)
        a = self._assistant
        if a is not None:
            a.speaker.stop()
            if self.busy and hasattr(a, "mark_stopped"):
                a.mark_stopped()  # for the Activity view
            agent = getattr(a, "_agent", None)
            if agent is not None:
                agent.stop.set()
        if self.busy:
            self.view.note("Stopped.")

    # ---- the bridge: a task from Claude Code or another program (bridge.py) ---------------

    def bridge(self, request: dict, progress: Callable[[str], bool] | None = None) -> dict:
        """One request from a program, over the bridge; returns the last line for it. A task runs like one
        you typed (you see it in the panel, and can stop or redirect him), with three differences: only you
        can answer his questions, he treats the task as something he read but you didn't write, and it
        needs Live or Full access. `progress` gets what he says and does as it happens."""
        op, task, who = request.get("op"), request.get("task", ""), request.get("from") or "Another program"
        if (self.cfg.bridge or "off").lower() != "on":
            return {"result": "bridge off"}
        if op == "status":
            return {"result": "ok", "state": self.state, "busy": self.busy, "control": self.cfg.control,
                    "task": self._bridge_task}
        if op == "stop":
            return self._stop_bridge(f"{who} stopped him.")
        if op not in {"do", "look"}:
            return {"error": f"unknown op {op!r}"}
        if not task:
            return {"error": "no task"}
        from ..screen.agent import ACTING, control_mode

        look = op == "look"
        mode = control_mode(self.cfg, look)
        if mode == "off":
            return {"result": "screen off"}
        if not look and mode not in ACTING | {"dry-run"}:
            return {"result": "points only", "control": mode}
        finished = threading.Event()
        last: dict = {"result": "error"}
        tap = BridgeTap(progress, on_gone=lambda: self._stop_bridge("The program that asked has gone, so I stopped."))

        def work() -> None:
            try:
                self._set("thinking")
                shown = getattr(self.view, "from_program", None)
                if shown is not None:
                    shown(who, task)
                else:
                    self.view.you(f"{who}: {task}")
                if self.log:
                    self.log(f"{who} (over the bridge, {op}): {task}")
                assistant = self.assistant()
                if self._console is not None:
                    self._console.tap = tap
                last["result"] = assistant.on_screen(task, look=look, outside=who)
            except Exception as e:
                last["problem"] = f"{type(e).__name__}: {e}"
                raise  # _start shows it in the panel
            finally:
                if self._console is not None:
                    self._console.tap = None
                last.update(said=tap.said, did=tap.did)
                self._bridge_task = ""
                finished.set()

        with self._bridge_lock:
            if self.busy:
                return {"result": "busy"}
            self._bridge_task = task
            if not self._start(work, suggest=False):  # Claude Code's task: you may not be watching
                self._bridge_task = ""
                return {"result": "busy"}
        finished.wait()
        return last

    def _stop_bridge(self, note: str) -> dict:
        """Stop the task running now, only if a program sent it: a program never stops one of yours."""
        if not (self._bridge_task and self.busy):
            return {"result": "nothing to stop"}
        self.view.note(note)
        self.stop()
        return {"result": "stopped"}

    # ---- speech to text --------------------------------------------------------------

    def stt(self):
        with self._stt_lock:
            if self._stt is None:
                self._stt = (self._make_stt or default_stt)(self.cfg)
                if hasattr(self._stt, "progress"):
                    self._stt.progress = self._speech_progress
            return self._stt

    def _speech_progress(self, text: str) -> None:
        """How his ears' download goes: a line that changes in place; when it's done, a note."""
        show = getattr(self.view, "progress", None)
        finished = "ready" in text or "couldn't" in text
        if show is not None:
            show("" if finished else text)
        if finished or show is None:
            self.view.note(text)
        if finished and self.log:
            self.log(f"speech model: {text}")

    def warm_up(self) -> None:
        """Load the speech model in the background, so the first spoken request is quick."""

        def run() -> None:
            try:
                stt = self.stt()
                if self._ears is not None:
                    self._ears.stt = stt
                load = getattr(stt, "load", None)
                if load:
                    load()
            except Exception as e:
                if self.log:
                    self.log(f"speech model: {e}")

        threading.Thread(target=run, name="skipper-stt-load", daemon=True).start()

    # ---- settings --------------------------------------------------------------------

    def update(self, field: str, value: str) -> None:
        """A setting changed in the panel: use it from the next request on, and save it."""
        if getattr(self.cfg, field, None) == value:
            return
        setattr(self.cfg, field, value)
        if self._save:
            self._save({field: value})
        if field == "language":
            with self._stt_lock:
                stt = self._stt
                if stt is not None and type(stt).__name__ == "MLXWhisper":
                    stt.language = value  # same model, new language: no reload
                else:
                    self._stt = None
        elif field == "stt":
            with self._stt_lock:
                self._stt = None
            if self._ears is not None and value != "sarvam":  # he's working and listening: not to Sarvam any more
                self._ears.stt = None  # until warm_up has the new one, a moment later
            if value == "sarvam" and not self.cfg.api_key("sarvam"):
                from ..speech.sarvam import NO_KEY

                self.view.note(f"{NO_KEY}.")
            else:
                self.listen_for_name()  # it stops with ears that aren't on this Mac
                self.warm_up()  # the model on the Mac may need loading again
        elif field in {"control", "tts", "responses", "speed", "mouse_speed", "pointer", "model"}:
            self._rebuild()
        elif field == "hands_free":
            self.listen_for_name()
        elif field == "wake_word":
            self._listen_for(value)
        if field == "control" and self.on_control is not None:
            try:
                self.on_control(value)  # SKIPPER.app: ask for what that level needs, now that you chose it
            except Exception as e:
                if self.log:
                    self.log(f"permissions: {e}")

    def _listen_for(self, word: str) -> None:
        """A new wake word, from the next thing you say: his ears while he works listen for it, and the
        speech model is primed with it so it spells it right (no reload)."""
        ears = self._ears
        if ears is not None:
            ears.wake_word = word
        with self._stt_lock:
            stt = self._stt
        if stt is None:
            return
        from ..speech.stt import spoken_wake_word

        spoken = spoken_wake_word(self.cfg)
        if hasattr(stt, "who"):  # Whisper on the Mac
            stt.who = spoken
        elif hasattr(stt, "hint"):
            stt.hint = f"{spoken}."

    def _rebuild(self) -> None:
        """New brain, hands or voice for the next request; the conversation so far is kept."""
        old = self._assistant
        if old is None:
            return
        if self.busy:  # finish the request running now first
            threading.Thread(target=lambda: (self.wait(), self._rebuild()), daemon=True).start()
            return
        self._assistant = None
        new = self.assistant()
        if hasattr(new, "take_over"):
            new.take_over(old)
        else:
            new.history = list(old.history)

    def reset_memory(self) -> int:
        from ..memory import Memory

        return Memory(self.cfg.home).reset()

    def delete_history(self) -> bool:
        """Settings > Delete history: what you asked and what he did, gone from this Mac, with Undo for those steps.
        Not while he works (False). What he remembers about you, and routines, stay."""
        if self.busy:
            return False
        a = self._assistant
        if a is not None:
            a.history = []
            a.last_request, a.unread = "", []
        for name in ("journal.jsonl", "journal.jsonl.bak"):
            (self.cfg.home / name).unlink(missing_ok=True)
        log = self.cfg.home / "app.log"
        if log.exists():
            os.truncate(log, 0)  # it stays open for the next line
        return True

    def instructions(self) -> str:
        from ..memory import Memory

        return Memory(self.cfg.home).instructions()

    def about(self) -> str:
        from ..memory import Memory

        return Memory(self.cfg.home).about()

    def set_about(self, text: str) -> int:
        """Settings > About you (#24). How many lines weren't kept."""
        from ..memory import Memory

        return Memory(self.cfg.home).set_about(text)

    def set_instructions(self, text: str) -> None:
        from ..memory import Memory

        Memory(self.cfg.home).set_instructions(text)


class BridgeTap:
    """What he says and does during a bridge task: kept for the last line, and sent as progress.
    When the program has gone (progress can't be sent), on_gone stops him."""

    KEEP = 200  # lines of each kind

    def __init__(self, progress: Callable[[str], bool] | None, on_gone: Callable[[], None]) -> None:
        self.progress, self.on_gone = progress, on_gone
        self.said: list[str] = []
        self.did: list[str] = []
        self.gone = False

    def __call__(self, tag: str, text: str) -> None:
        kind = tag.strip().rstrip(":")
        if kind == "skipper":
            into, line = self.said, text
        elif kind in {"⚙", "·"}:
            into, line = self.did, f"({text})"
        else:
            return
        if len(into) < self.KEEP:
            into.append(text)
        if self.progress is not None and not self.gone and not self.progress(line):
            self.gone = True
            self.on_gone()


# ---- the real pieces (replaced in tests) ------------------------------------------------


def default_assistant(cfg: Config, console: Console):
    """The assistant with this Mac's brain and voice. His replies are always shown in the panel;
    he speaks them too when Settings > Responses says so."""
    from ..assistant import Assistant
    from ..config import NO_VOICE, panel_voice, split_spec
    from ..memory import Memory
    from ..providers import create_provider
    from ..speech.tts import NoVoice, Speaker, TTSUnavailable, create_engine

    voice = panel_voice(cfg)
    try:
        engine = NoVoice() if split_spec(voice)[0] in NO_VOICE else create_engine(replace(cfg, tts=voice))
    except TTSUnavailable as e:
        console.warn(f"No voice ({e}); replies are shown only.")
        engine = NoVoice()
    speaker = Speaker(engine, on_error=console.warn)
    return Assistant(cfg, create_provider(cfg), speaker, Memory(cfg.home), console)


def default_stt(cfg: Config):
    from ..speech.stt import create_stt

    return create_stt(cfg)


def default_mic(on_level: Callable[[float], None]):
    from ..speech.mic import Microphone

    return Microphone(on_level=on_level)
