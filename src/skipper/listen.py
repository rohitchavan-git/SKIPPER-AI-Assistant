"""Hands-free mode: listen, wait for the wake word, answer, repeat.

  wake word    "Rohit, what's on my mind?" Anything said without it is ignored.
  follow-up    for a few seconds after he answers, talk again without the wake word
  --no-wake    every sentence is for him
  --ptt        press Enter, then speak (no wake word)
  --barge-in   talk over him to interrupt (use headphones, or he may hear himself)

Without barge-in the microphone is muted while he thinks and talks. While he uses your apps it is on
(speech/ears.py): "stop" stops him, "Rohit, ..." gives him a new task, and you can answer him
questions by voice (or type y or n).

While you talk to him, what you have said so far is read at your pauses (speech/live.py), so
"Rohit, open Notes and ..." opens Notes before you finish, and the reading at the pause after your
last word is usually the whole sentence already.

Pause in the middle of a sentence and he waits for the rest (speech/patience.py).
"""

from __future__ import annotations

import queue
import random
import re
import select
import sys
import time

from .assistant import Assistant
from .config import Config
from .console import Console
from .languages import heard_style, phrase
from .speech.ears import Ears, ears_languages
from .speech.mic import Microphone
from .speech.patience import hear_out, join, patient
from .speech.stt import STT, STTError
from .speech.tts import Speaker

from .wake import find_wake  # noqa: E402,F401  (also imported from here by others)


def run_listen(
    assistant: Assistant,
    speaker: Speaker,
    stt: STT,
    cfg: Config,
    out: Console,
    wake: bool = True,
    ptt: bool = False,
    barge_in: bool = False,
    mic: Microphone | None = None,
) -> int:
    def on_start() -> None:
        if barge_in and speaker.busy:
            speaker.stop()

    mic = mic or Microphone(on_speech_start=on_start, boost_db=(lambda: 10.0 if speaker.busy else 0.0) if barge_in else None)
    handling = [False]  # he is answering: no early readings meanwhile (his ears may be listening)
    opened: list[str] = []  # the app opened while you talked
    held: list[str] = []  # what you said before a pause he is waiting through (#14)
    follow_up_until = 0.0

    def heard_so_far(text: str, language: str, paused: bool) -> None:
        if handling[0] or opened:
            return
        addressed, request = find_wake(join("".join(held), text), cfg.wake_word)
        if not request or not (addressed or time.monotonic() < follow_up_until or not wake or ptt):
            return
        start = assistant.opening(request, complete=paused)
        if start is None:
            return
        opened.append(start.app)
        out.info(f"(opening {start.app} while you talk)")
        if assistant.actions.run(f"open_app {start.app}"):  # it didn't open: tried again, and explained, at the end
            opened.clear()

    live = None
    if (cfg.act_while_talking or "on").lower() == "on" and getattr(stt, "live_ok", False):
        from .speech.live import LiveTranscriber

        live = LiveTranscriber(stt, mic.rate, heard_so_far)
        mic.on_so_far = lambda pcm, spoken, paused: None if handling[0] else live.offer(pcm, spoken, paused)

    def read(audio: bytes) -> tuple[str, str]:
        if live is not None:
            text, heard = live.final(audio, getattr(audio, "spoken_ms", getattr(mic.vad, "spoken_ms", 0.0)))
        else:
            text, heard = stt.transcribe(audio, mic.rate), getattr(stt, "last_language", "") or ""
        return text.strip(), heard

    mic.start()
    if not barge_in or ptt:
        mic.mute()
    pending: list[tuple[str, str]] = []  # new tasks said while he worked
    if (cfg.listen_while_working or "on").lower() == "on":
        _give_ears(assistant, speaker, stt, cfg, out, mic, pending, unmute_after=barge_in and not ptt)
    how = "Press Enter, then speak." if ptt else (
        f"Say \"{cfg.wake_word.title()}, ...\" to talk to him." if wake else "Just talk; every sentence goes to him.")
    out.info(f"Listening ({stt.name}). {how} Ctrl+C stops him talking; Ctrl+C again quits.")
    assistant.say(assistant.greeting())
    out.end()
    try:
        while True:
            try:
                if not barge_in or ptt:
                    speaker.wait()
                    quiet = 0.3 - (time.monotonic() - speaker.last_spoke)
                    if quiet > 0:
                        time.sleep(quiet)  # let the room go quiet after his last word
                if ptt:
                    input()  # Enter to talk
                    out.info("listening...")
                    mic.unmute()
                    pcm = mic.get(timeout=12)
                    if pcm is None:
                        mic.mute()
                        out.info("(didn't hear anything)")
                        continue
                else:
                    if not barge_in and mic.muted.is_set():
                        mic.unmute()
                    pcm = mic.get(timeout=0.3)
                    if pcm is None:
                        continue
                in_follow_up = time.monotonic() < follow_up_until  # as you spoke, however long he then waits

                def for_him(said: str, in_follow_up: bool = in_follow_up) -> str | None:
                    addressed, request = find_wake(said, cfg.wake_word)
                    return request if addressed or in_follow_up or not wake or ptt else None

                if not patient(cfg) and (ptt or not barge_in):
                    mic.mute()
                try:
                    if patient(cfg):  # the microphone stays on: you may only be pausing (#14)
                        text, heard = hear_out(mic, read, pcm, for_him, on_piece=lambda said: held.__setitem__(
                            slice(None), [said]))
                    else:
                        text, heard = read(pcm)
                except STTError as e:
                    out.error(f"speech-to-text failed: {e}")
                    continue
                finally:
                    if ptt or not barge_in:
                        mic.mute()
                    held.clear()
                    early, opened[:] = list(opened), []
                if not text or not re.search(r"\w", text):
                    continue
                addressed, request = find_wake(text, cfg.wake_word)
                if not (addressed or in_follow_up or not wake or ptt):
                    out.info(f"(heard, not for me: {text})")
                    continue
                out.you(text)
                if not request:
                    assistant.say(random.choice([f"Yes, {cfg.title}?", "I'm listening.", f"{cfg.title}?"]))
                    out.end()
                    speaker.wait()
                    follow_up_until = time.monotonic() + cfg.follow_up_s
                    continue
                handling[0] = True
                try:
                    if not assistant.handle(request, heard_style(heard, request), opened=early[0] if early else ""):
                        speaker.wait()
                        return 0
                    while pending:  # "Rohit, ..." while he worked: do that now
                        request, language = pending.pop(0)
                        out.you(request)
                        if not assistant.handle(request, language):
                            speaker.wait()
                            return 0
                finally:
                    handling[0] = False
                speaker.wait()
                follow_up_until = time.monotonic() + cfg.follow_up_s
            except KeyboardInterrupt:
                if speaker.busy:
                    speaker.stop()
                    out.end()
                    out.info("(stopped)")
                    continue
                raise
    except (KeyboardInterrupt, EOFError):
        out.end()
        speaker.stop()
        return 0
    finally:
        mic.stop()
        if live is not None:
            live.close()


def _give_ears(assistant: Assistant, speaker: Speaker, stt: STT, cfg: Config, out: Console, mic: Microphone,
               pending: list[tuple[str, str]], unmute_after: bool = False) -> Ears:
    """While he uses your apps, listen: "stop", "Rohit, ...", and spoken answers to his questions."""
    from .cli import ask_in_terminal
    from .screen.safety import click_only

    answers: queue.Queue[bool] = queue.Queue()

    def stop() -> None:
        assistant.stop_screen("you said stop")
        speaker.stop()

    def redirect(text: str, language: str) -> None:
        pending.append((text, language))
        assistant.stop_screen(quietly=True)

    def lang() -> str:
        return getattr(getattr(assistant, "_agent", None), "lang", "") or "en"

    ears = Ears(mic, stt, cfg.wake_word, on_stop=stop, on_redirect=redirect, on_answer=answers.put,
                languages=ears_languages(cfg.language),
                quiet=lambda: speaker.busy or time.monotonic() - speaker.last_spoke < 0.4,
                log=lambda line: out.info(f"({line})"),
                on_refused_yes=lambda: out.info(phrase("type_y_to_pay", lang())),
                on_unsure_yes=lambda: out.info(phrase("type_y_unsure", lang())))

    def on_screen(active: bool) -> None:
        if active:
            ears.start()
        else:
            ears.close()
            if unmute_after:
                mic.unmute()

    def confirm(question: str) -> bool:
        if not ears.running:
            return ask_in_terminal(question)
        while not answers.empty():
            answers.get_nowait()
        ears.expect(True, accept_yes=not click_only(question))
        try:
            return answer_by_voice_or_typing(answers, alive=lambda: ears.running)
        finally:
            ears.expect(False)

    assistant.on_screen_change = on_screen
    assistant.confirm = confirm
    return ears


def answer_by_voice_or_typing(answers: queue.Queue, timeout: float = 120.0, stdin=None,
                              alive=lambda: True) -> bool:
    """Wait for a spoken yes/no (from the ears) or a typed line, whichever comes first. Silence is no,
    and so is his task ending while he waits (alive() turning False)."""
    stdin = stdin or sys.stdin
    typing = hasattr(stdin, "isatty") and stdin.isatty()
    print("  say yes or no" + (", or type y/N: " if typing else ""), end="", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and alive():
        try:
            yes = answers.get(timeout=0.2)
            print("yes (said)" if yes else "no (said)")
            return yes
        except queue.Empty:
            pass
        if typing and select.select([stdin], [], [], 0)[0]:
            line = stdin.readline()
            return line.strip().lower() in {"y", "yes", "ok", "sure", "go", "go ahead", "do it"}
    print()
    return False
