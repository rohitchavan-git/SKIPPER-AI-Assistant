"""What the panel does, apart from drawing it: requests typed or spoken, Stop, questions,
settings. It runs each request in a worker thread and tells the view what to show.

    view (main thread)  ──submit / listen / stop / answer──►  Controller  ──►  Assistant (worker)
        ▲                                                                       │
        └──── state, your words, her sentences, notes, mic level, Yes/No ◄──────┘

States: idle, listening, thinking, acting (she is using your apps), asking (Yes/No shown).

A task can also come from Claude Code, over the bridge (bridge.py, Controller.bridge): it runs like
one you typed, but only you answer her questions, she treats it as something she read, and it is off
until you turn on "Claude Code can ask her".

While you talk, what you have said so far is read at your pauses (speech/live.py): your words appear as
you speak, and when you start with "open Notes ..." (in any of her languages) Notes opens before you
finish. Only opening an app is done early; the rest waits for your whole sentence.

While she acts, her ears are on (speech/ears.py): "stop" stops her, "Friday, ..." gives her a new task,
and her questions can be answered by voice. Only once the microphone has worked in the panel, so
macOS never asks for it in the middle of her clicking.
"""

from __future__ import annotations

import threading
import time
from typing import Callable, Protocol

from ..config import Config
from ..console import Console
from ..languages import heard_style, is_stop, phrase, yes_or_no
from ..screen.safety import money_risk
from ..wake import find_wake

LISTEN_FOR_S = 10.0  # how long to wait for you to start talking
ASK_TIMEOUT_S = 120.0  # an unanswered question counts as no


class View(Protocol):
    def set_state(self, state: str) -> None: ...
    def you(self, text: str) -> None: ...  # what you typed or said
    def her(self, sentence: str) -> None: ...  # one sentence of her reply
    def note(self, text: str) -> None: ...  # what she is doing, and problems
    def level(self, value: float) -> None: ...  # the microphone, 0..1
    # optional: def hearing(self, text: str) -> None  # your words so far, while you are still talking
    def ask(self, question: str) -> None: ...  # show Yes and No; the answer comes back through answer()
    def release_focus(self) -> None: ...  # she is about to use your apps: give the keyboard back
    # optional: in_bar(), take_back(), give_back(): you type to her while she works (screen/hands.py)


class PanelConsole(Console):
    """The assistant's output, sent to the panel instead of a terminal."""

    def __init__(self, view: View, live: Callable[[], bool], log: Callable[[str], None] | None = None) -> None:
        super().__init__()
        self.view, self.live, self.log = view, live, log
        self.tap: Callable[[str, str], None] | None = None  # a bridge task: what she says and does, for the program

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
        self._to(self.view.her, sentence, "her:")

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
        self._answer: list[bool] = []
        self._answered = threading.Event()
        self._ears = None  # listening while she acts
        self._ears_mic = None
        self._pending: tuple[str, str] | None = None  # a new task said while she worked: (words, language)
        self._question = ""  # what she is asking now
        self._console: PanelConsole | None = None
        self._bridge_task = ""  # the task running now, when a program sent it over the bridge
        self._bridge_lock = threading.Lock()

    # ---- state ------------------------------------------------------------------

    @property
    def busy(self) -> bool:
        return self._worker is not None and self._worker.is_alive()

    def _set(self, state: str) -> None:
        self.state = state
        self.view.set_state(state)

    def _start(self, work: Callable[[], None]) -> bool:
        if self.busy:
            return False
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
                self._set("idle")

        self._worker = threading.Thread(target=run, name="friday-request", daemon=True)
        self._worker.start()
        return True

    def wait(self, timeout: float | None = None) -> None:
        """For tests and quitting: until the request running now has finished."""
        if self._worker is not None:
            self._worker.join(timeout)

    # ---- the assistant -------------------------------------------------------------

    def assistant(self):
        if self._assistant is None:
            console = self._console = PanelConsole(self.view, lambda: not self._quiet.is_set(), self.log)
            self._assistant = self._make_assistant(self.cfg, console)
            self._assistant.confirm = self._ask
            if hasattr(self.view, "in_bar"):
                self._assistant.keyboard = self.view
            self._assistant.on_screen_change = self._on_screen
        return self._assistant

    def _on_screen(self, active: bool) -> None:
        if active:
            self.view.release_focus()  # keys she presses (or you, following her steps) go to your app
            self._start_ears()
            showing = getattr(self._assistant, "screen_mode", "") in {"guide", "look"}
            self._set("guiding" if showing else "acting")  # guiding: she points, you click
        else:
            self._close_ears()
            if self.state in {"acting", "guiding"}:
                self._set("thinking")

    # ---- her ears, while she acts --------------------------------------------------------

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
                    on_answer=self.answer, log=self.log, languages=ears_languages(self.cfg.language),
                    quiet=lambda: bool(getattr(speaker, "busy", False))
                    or time.monotonic() - getattr(speaker, "last_spoke", 0.0) < 0.4,
                    on_refused_yes=lambda: self.view.note(phrase("click_yes_to_pay", self._lang())))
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
        """You said "stop" (or her name) while she worked."""
        a = self._assistant
        if a is not None:
            a.stop_screen("you said stop")
            a.speaker.stop()
        self.answer(False)

    def _redirect(self, text: str, language: str) -> None:
        """You said "Friday, ..." while she worked: stop, then do that instead."""
        self._pending = (text, language)
        if self._assistant is not None:
            self._assistant.stop_screen(quietly=True)
        self.answer(False)

    def _next_job(self) -> Callable[[], None] | None:
        pending, self._pending = self._pending, None
        agent = getattr(self._assistant, "_agent", None)
        unread = agent.take_told() if agent is not None and hasattr(agent, "take_told") else []
        if pending is None and unread:  # you typed while she finished: that's the next request
            text = " ".join(t.rstrip(".") + "." for t in unread)
            pending = (text, heard_style("", text))
        if pending is None or self._quiet.is_set():
            return None
        text, language = pending

        def job() -> None:
            self._set("thinking")
            self.view.you(text)
            if self.log:
                self.log(f"you (while she worked): {text}")
            self.assistant().handle(text, language)

        return job

    def _ask(self, question: str) -> bool:
        if self._quiet.is_set():
            return False
        before = self.state
        self._answer.clear()
        self._answered.clear()
        ears = self._ears
        if ears is not None:  # a spoken no always counts; a spoken yes, unless it spends money
            ears.expect(True, accept_yes=not money_risk(question))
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
            self.view.release_focus()  # you may have clicked Yes in the panel: her keys go to your app again
        return yes

    def answer(self, yes: bool) -> None:
        """Yes or No, from the panel's buttons."""
        self._answer[:] = [yes]
        self._answered.set()

    # ---- requests ------------------------------------------------------------------

    def submit(self, text: str) -> bool:
        """A typed request. While she is busy, see typed_while_busy. False when empty."""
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
            self.assistant().handle(text, heard_style("", text))

        return self._start(work)

    def typed_while_busy(self, text: str) -> bool:
        """You typed while she works: "stop" stops her, "yes" or "no" answers her question, "Friday, ..."
        is a new task instead, and anything else joins the task she is doing (or comes next)."""
        addressed, rest = find_wake(text, self.cfg.wake_word)
        words = rest if addressed else text
        lang = heard_style("", words) or self._lang()
        if self.log:
            self.log(f"you (typed, while she worked): {text}")
        if self.state == "asking":
            yes = yes_or_no(words) if words else None
            if yes is True and money_risk(self._question):
                self.view.note(phrase("click_yes_to_pay", lang))
                return True
            if yes is not None:
                self.answer(yes)
                return True
            if words and not is_stop(words) and not addressed:  # "no, change the subject first"
                self.answer(False)
                self._pending = (words, lang)
                return True
        if not words or is_stop(words):
            self.stop()  # the same as the Stop button
            return True
        if addressed:
            self._redirect(words, lang)
            return True
        a = self._assistant
        if a is not None and self.state in {"acting", "guiding"} and a.tell_screen(words):
            self.view.note(phrase("added", lang, text=words))
            return True
        if self._pending is not None:  # two things typed while she thinks: both come next, in order
            words = f"{self._pending[0].rstrip('.')}. {words}"
        self._pending = (words, lang)
        self.view.note(phrase("next", lang, text=words))
        return True

    def listen(self) -> bool:
        """The microphone button: hear one request, then answer it."""
        return self._start(self._hear_and_answer)

    def stop_listening(self) -> None:
        """Clicking the waveform: that's all, answer what you heard so far."""
        self._stop_listening.set()

    def _hear_and_answer(self) -> None:
        from ..speech.mic import MicUnavailable

        self._set("listening")
        try:
            mic = (self._make_mic or default_mic)(self.view.level)
        except MicUnavailable as e:
            self.view.note(str(e))
            return
        opened: list[str] = []  # the app opened while you talked
        live = None
        stt = self.stt()
        if (self.cfg.act_while_talking or "on").lower() == "on" and getattr(stt, "live_ok", False):
            from ..speech.live import LiveTranscriber

            live = LiveTranscriber(stt, mic.rate, lambda text, language, paused: self._heard_so_far(text, paused, opened))
            mic.on_so_far = live.offer
        try:
            mic.start()
        except MicUnavailable as e:
            if live is not None:
                live.close()
            self.view.note(str(e))
            return
        try:
            self._listen_and_answer(mic, stt, live, opened)
        finally:
            if live is not None:
                live.close()

    def _heard_so_far(self, text: str, paused: bool, opened: list[str]) -> None:
        """A reading of what you have said so far: show it, and open the app you named."""
        if self._quiet.is_set() or self.state != "listening":
            return
        addressed, rest = find_wake(text, self.cfg.wake_word)
        request = rest if addressed and rest else text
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

    def _listen_and_answer(self, mic, stt, live, opened: list[str]) -> None:
        pcm = None
        try:
            mic.unmute()
            started = time.monotonic()
            while pcm is None:
                pcm = mic.get(timeout=0.1)
                if self._quiet.is_set():
                    return
                if self._stop_listening.is_set():
                    break
                if pcm is None and not mic.vad.active and time.monotonic() - started > LISTEN_FOR_S:
                    break
        finally:
            mic.stop()
            self.view.level(0.0)
        if pcm is None and self._stop_listening.is_set():
            pcm = mic.take() or None
        if not pcm:
            self.view.note("I didn't hear anything.")
            return
        self._set("thinking")
        if live is not None:  # usually already read, at the pause after your last word
            text, language = live.final(pcm, getattr(mic.vad, "spoken_ms", 0.0))
            text = text.strip()
        else:
            text = stt.transcribe(pcm, mic.rate).strip()
            language = getattr(stt, "last_language", "") or ""
        if not text or self._quiet.is_set():
            if not text:
                self.view.note("I couldn't make out any words.")
            return
        try:
            self.mic_marker().touch()  # the microphone works here: her ears may listen while she acts
        except OSError:
            pass
        addressed, rest = find_wake(text, self.cfg.wake_word)
        request = rest if addressed and rest else text
        self.view.you(request)
        if opened:
            self.view.note(f"Opened {opened[0]} while you were talking")
        if self.log:
            self.log(f"you (said, {language or '?'}): {request}")
        self.assistant().handle(request, heard_style(language, request), opened=opened[0] if opened else "")

    def stop(self) -> None:
        """The Stop button (or Esc): stop listening, talking and acting, and drop the rest of the reply."""
        self._quiet.set()
        self._stop_listening.set()
        self.answer(False)
        a = self._assistant
        if a is not None:
            a.speaker.stop()
            agent = getattr(a, "_agent", None)
            if agent is not None:
                agent.stop.set()
        if self.busy:
            self.view.note("Stopped.")

    # ---- the bridge: a task from Claude Code or another program (bridge.py) ---------------

    def bridge(self, request: dict, progress: Callable[[str], bool] | None = None) -> dict:
        """One request from a program, over the bridge; returns the last line for it. A task runs like one
        you typed (you see it in the panel, and can stop or redirect her), with three differences: only you
        can answer her questions, she treats the task as something she read but you didn't write, and it
        needs Live or Full access. `progress` gets what she says and does as it happens."""
        op, task, who = request.get("op"), request.get("task", ""), request.get("from") or "Another program"
        if (self.cfg.bridge or "off").lower() != "on":
            return {"result": "bridge off"}
        if op == "status":
            return {"result": "ok", "state": self.state, "busy": self.busy, "control": self.cfg.control,
                    "task": self._bridge_task}
        if op == "stop":
            return self._stop_bridge(f"{who} stopped her.")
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
            if not self._start(work):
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
            return self._stt

    def warm_up(self) -> None:
        """Load the speech model in the background, so the first spoken request is quick."""

        def run() -> None:
            try:
                stt = self.stt()
                load = getattr(stt, "load", None)
                if load:
                    load()
            except Exception as e:
                if self.log:
                    self.log(f"speech model: {e}")

        threading.Thread(target=run, name="friday-stt-load", daemon=True).start()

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
        elif field in {"control", "tts", "speed", "mouse_speed", "pointer", "model"}:
            self._rebuild()

    def _rebuild(self) -> None:
        """New brain, hands or voice for the next request; the conversation so far is kept."""
        old = self._assistant
        if old is None:
            return
        if self.busy:  # finish the request running now first
            threading.Thread(target=lambda: (self.wait(), self._rebuild()), daemon=True).start()
            return
        self._assistant = None
        self.assistant().history = list(old.history)

    def reset_memory(self) -> int:
        from ..memory import Memory

        return Memory(self.cfg.home).reset()

    def instructions(self) -> str:
        from ..memory import Memory

        return Memory(self.cfg.home).instructions()

    def set_instructions(self, text: str) -> None:
        from ..memory import Memory

        Memory(self.cfg.home).set_instructions(text)


class BridgeTap:
    """What she says and does during a bridge task: kept for the last line, and sent as progress.
    When the program has gone (progress can't be sent), on_gone stops her."""

    KEEP = 200  # lines of each kind

    def __init__(self, progress: Callable[[str], bool] | None, on_gone: Callable[[], None]) -> None:
        self.progress, self.on_gone = progress, on_gone
        self.said: list[str] = []
        self.did: list[str] = []
        self.gone = False

    def __call__(self, tag: str, text: str) -> None:
        kind = tag.strip().rstrip(":")
        if kind == "her":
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
    """The assistant with this Mac's brain and voice. Her replies are always shown in the panel;
    with a voice chosen in Replies, she speaks them too."""
    from ..assistant import Assistant
    from ..config import split_spec
    from ..memory import Memory
    from ..providers import create_provider
    from ..speech.tts import NoVoice, Speaker, TTSUnavailable, create_engine

    vendor = split_spec(cfg.tts)[0]
    try:
        engine = NoVoice() if vendor in {"screen", "caption", "captions", "subtitles", "off"} else create_engine(cfg)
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
