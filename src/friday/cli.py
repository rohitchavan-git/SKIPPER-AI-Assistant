"""Command line.

  friday                       hands-free: say "Friday, ..." (falls back to chat without a microphone)
  friday listen [--ptt] [--no-wake] [--barge-in]
  friday app                   the panel: a floating bar you open with ⌃Space, type or talk to (macOS)
  friday install-app           make FRIDAY.app, to open her like any Mac app (Spotlight, at login)
  friday chat ["one question"] type to her, she replies on screen
  friday do "task"             she does it on screen (with --control live or full; guide mode points)
  friday look ["question"]     she looks at the screen and answers
  friday instructions ["..."]  show or set your standing instructions (--clear to remove)
  friday memory [reset]        show what she remembers, or forget it all
  friday say "text"            hear her voice
  friday voices                list the system voices
  friday doctor                check the setup
  friday --demo chat           everything, with no key and no network
"""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .config import Config
from .console import Console, dim


def _options() -> argparse.ArgumentParser:
    # SUPPRESS: an option given before the command ("friday --demo chat") must not be
    # reset by the subcommand's own copy of it.
    p = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    g = p.add_argument_group("brain and voice")
    g.add_argument("--model", help="chatgpt (your ChatGPT plan, default), claude-code (your Claude plan), openai[:model] (API key), "
                                    "ollama:llama3.2 ...")
    g.add_argument("--demo", action="store_true", help="scripted replies: no key, no network")
    g.add_argument("--effort", choices=["low", "medium", "high"], help="Claude thinking effort (default low)")
    g.add_argument("--tts", help="how she replies: screen (text on screen, the default) | system | "
                   "openai[:voice] | elevenlabs[:voice id] (spoken) | off (terminal only)")
    g.add_argument("--voice", help="voice name (macOS: Moira, Samantha, Daniel, Rishi...; OpenAI: coral, nova...)")
    g.add_argument("--rate", type=int, help="speaking rate in words per minute (system voice)")
    g.add_argument("--stt", help="speech to text: auto (default) | mlx[:turbo|small] (on this Mac, any language) "
                                 "| openai[:model] | groq[:model] | local[:size]")
    g.add_argument("--language", help="your language: an ISO code (en, hi, mr, es...) or hinglish (default: auto)")
    g = p.add_argument_group("persona and actions")
    g.add_argument("--name", help="her name (default Friday)")
    g.add_argument("--title", help="what she calls you (default Boss)")
    g.add_argument("--wake-word", dest="wake_word", help="word that gets her attention (default: friday)")
    g.add_argument("--no-actions", dest="actions", action="store_false", help="talk only, never touch the computer")
    g.add_argument("--dry-run", dest="dry_run", action="store_true", help="print commands instead of running them")
    g = p.add_argument_group("screen")
    g.add_argument("--control", choices=["off", "guide", "dry-run", "live", "full"],
                   help="off | guide: look and point (default) | dry-run: print the first step | live: click and "
                        "type, asking before sending or deleting | full: Full access, acts without asking (still "
                        "asks before paying, and before sending once she has read a page or a mail; never "
                        "presses Submit)")
    g.add_argument("--mouse-speed", dest="mouse_speed", choices=["fast", "slow"], help="slow: a glide you can follow")
    g.add_argument("--pointer", choices=["keep", "move"],
                   help="keep (default): press buttons without moving your pointer, when she can; move: every click moves it")
    return p


def build_parser() -> argparse.ArgumentParser:
    opts = _options()
    parser = argparse.ArgumentParser(
        prog="friday", parents=[opts], description="A personal assistant on ChatGPT that sees your screen and replies on screen.",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n", 2)[2],
    )
    parser.add_argument("--version", action="version", version=f"friday {__version__}")
    sub = parser.add_subparsers(dest="command")
    listen = sub.add_parser("listen", parents=[opts], help="hands-free voice mode (default)")
    listen.add_argument("--ptt", action="store_true", help="push to talk: press Enter, then speak")
    listen.add_argument("--no-wake", dest="wake", action="store_false", help="no wake word: every sentence is for her")
    listen.add_argument("--barge-in", action="store_true", help="talk over her to interrupt (use headphones)")
    sub.add_parser("app", parents=[opts], help="the panel: open it with ctrl+space, type or talk (macOS)")
    sub.add_parser("install-app", parents=[opts], help="make ~/Applications/FRIDAY.app (macOS)")
    chat = sub.add_parser("chat", parents=[opts], help="type to her; she replies on screen")
    chat.add_argument("text", nargs="*", help="ask one thing and exit")
    say = sub.add_parser("say", parents=[opts], help="speak some text")
    say.add_argument("text", nargs="+")
    do = sub.add_parser("do", parents=[opts], help="do a task on screen")
    do.add_argument("text", nargs="+")
    look = sub.add_parser("look", parents=[opts], help="look at the screen and answer")
    look.add_argument("text", nargs="*")
    ins = sub.add_parser("instructions", parents=[opts], help="show or set your standing instructions")
    ins.add_argument("text", nargs="*")
    ins.add_argument("--clear", action="store_true", help="remove them")
    mem = sub.add_parser("memory", parents=[opts], help="show what she remembers, or reset it")
    mem.add_argument("action", nargs="?", choices=["show", "reset"], default="show")
    sub.add_parser("mcp", parents=[opts], help="let Claude Code hand her tasks (an MCP server; run it in a "
                   "terminal to see how to set it up)")
    sub.add_parser("voices", parents=[opts], help="list the system voices")
    sub.add_parser("doctor", parents=[opts], help="check what is set up and what is missing")
    return parser


_FIELDS = ("model", "effort", "tts", "voice", "rate", "stt", "language", "name", "title", "wake_word", "actions",
           "dry_run", "control", "mouse_speed", "pointer")


def _config(args: argparse.Namespace) -> Config:
    overrides = {f: getattr(args, f, None) for f in _FIELDS}
    if getattr(args, "demo", False):
        overrides["model"] = "demo"
    return Config.load(**overrides)


def _make_speaker(cfg: Config, out: Console):
    from .speech.tts import NoVoice, Speaker, TTSUnavailable, create_engine

    try:
        engine = create_engine(cfg, on_error=lambda m: out.warn(f"voice: {m}"))
    except TTSUnavailable as e:
        out.warn(f"No voice ({e}); replies will be text only.")
        engine = NoVoice()
    return Speaker(engine, on_error=lambda m: out.warn(m))


def _make_assistant(cfg: Config, out: Console):
    from .assistant import Assistant
    from .memory import Memory
    from .providers import ProviderError, create_provider

    speaker = _make_speaker(cfg, out)
    try:
        provider = create_provider(cfg)
    except ProviderError as e:
        out.error(str(e))
        return None, speaker
    assistant = Assistant(cfg, provider, speaker, Memory(cfg.home), out)
    assistant.confirm = ask_in_terminal
    return assistant, speaker


def ask_in_terminal(question: str) -> bool:
    """Yes or no, typed. Anything but yes is no; no terminal means no.
    She has just asked the question (printed, and spoken or captioned), so only the prompt is printed."""
    if not sys.stdin.isatty():
        return False
    try:
        answer = input(f"  {dim('yes or no')} [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer in {"y", "yes", "ok", "sure", "go", "go ahead", "do it"}


def cmd_screen(cfg: Config, text: list[str], out: Console, look: bool) -> int:
    assistant, speaker = _make_assistant(cfg, out)
    if assistant is None:
        return 2
    task = " ".join(text)
    out.info(f"{cfg.name} ({assistant.provider.name}, control: {assistant.screen_agent_mode(look)})")
    try:
        result = assistant.on_screen(task, look=look)
        speaker.wait()
    except KeyboardInterrupt:
        speaker.stop()
        result = "stopped"
    return 0 if result in {"done", "dry run", "declined", "stopped", "ready for you"} else 1


def cmd_instructions(cfg: Config, args: argparse.Namespace) -> int:
    from .memory import Memory

    memory = Memory(cfg.home)
    if getattr(args, "clear", False):
        memory.set_instructions("")
        print("Instructions removed.")
        return 0
    if args.text:
        memory.set_instructions(" ".join(args.text))
        print(f"Saved. She will follow these from now on ({memory.instructions_path}).")
        return 0
    current = memory.instructions()
    print(current or dim('No instructions yet. Set some: friday instructions "Keep answers under two sentences."'))
    return 0


def cmd_memory(cfg: Config, action: str) -> int:
    from .memory import Memory

    memory = Memory(cfg.home)
    if action == "reset":
        n = memory.reset()
        print(f"Forgot {n} thing{'s' if n != 1 else ''}." + (dim(f" A copy is in {memory.path}.bak") if n else ""))
        return 0
    facts = memory.facts()
    if not facts:
        print(dim("She doesn't remember anything about you yet."))
    for f in facts:
        print(f"  • {f}")
    return 0


def cmd_chat(cfg: Config, text: list[str], out: Console) -> int:
    assistant, speaker = _make_assistant(cfg, out)
    if assistant is None:
        return 2
    if text:
        try:
            assistant.handle(" ".join(text))
            speaker.wait()
        except KeyboardInterrupt:
            speaker.stop()
        return 0
    out.info(f"{cfg.name} ({assistant.provider.name}, voice: {speaker.engine.describe()}). "  # type: ignore[attr-defined]
             "Type and press Enter. Ctrl+C stops her talking; Ctrl+D or 'bye' quits.")
    assistant.say(assistant.greeting())
    out.end()
    while True:
        try:
            line = input(f"{dim('›')} ")
        except EOFError:
            out.end()
            break
        except KeyboardInterrupt:
            if speaker.busy:
                speaker.stop()
                print()
                continue
            print()
            break
        try:
            if not assistant.handle(line):
                speaker.wait()
                break
        except KeyboardInterrupt:
            speaker.stop()
            out.end()
    speaker.stop()
    return 0


def _warm_up(stt, out: Console) -> None:
    """Load the speech model in the background while she says hello, so your first command
    isn't slow (the first time ever, this is also when it downloads, ~460 MB)."""
    import threading

    load = getattr(stt, "load", None)
    if load is None:
        return

    def run() -> None:
        try:
            load()
        except Exception as e:  # she says so when you speak; here, only a note
            out.warn(f"speech model didn't load yet: {e}")

    threading.Thread(target=run, name="friday-stt-load", daemon=True).start()


def cmd_listen(cfg: Config, args: argparse.Namespace, out: Console) -> int:
    from .listen import run_listen
    from .speech.mic import MicUnavailable, Microphone  # noqa: F401
    from .speech.stt import STTError, create_stt

    try:
        import sounddevice  # noqa: F401
    except Exception:
        out.warn("No microphone support (pip install 'friday-assistant[voice]'), so: chat mode. Type to her.")
        return cmd_chat(cfg, [], out)
    try:
        stt = create_stt(cfg)
    except STTError as e:
        out.error(f"Can't listen: {e}")
        out.info("Falling back to chat mode. Type to her.")
        return cmd_chat(cfg, [], out)
    assistant, speaker = _make_assistant(cfg, out)
    if assistant is None:
        return 2
    _warm_up(stt, out)
    try:
        return run_listen(assistant, speaker, stt, cfg, out, wake=getattr(args, "wake", True),
                          ptt=getattr(args, "ptt", False), barge_in=getattr(args, "barge_in", False))
    except MicUnavailable as e:
        out.error(str(e))
        return 2


def cmd_say(cfg: Config, text: list[str], out: Console) -> int:
    speaker = _make_speaker(cfg, out)
    out.her(" ".join(text))
    out.end()
    speaker.say(" ".join(text))
    try:
        speaker.wait()
    except KeyboardInterrupt:
        speaker.stop()
    return 0


def cmd_voices() -> int:
    import platform

    from .speech.tts import mac_voices, voice_base

    if platform.system() != "Darwin":
        print("On Linux: espeak-ng --voices.  On Windows: Settings > Time & language > Speech.")
        return 0
    voices = mac_voices()
    for name, locale in voices:
        tag = "  ← Irish, the FRIDAY accent" if voice_base(name) == "Moira" else ""
        if locale.startswith("en") or locale.startswith("hi"):
            print(f"  {name:<28} {locale}{tag}")
    print(dim(f"\n{len(voices)} voices in all (`say -v ?`). Use one with --voice NAME or FRIDAY_VOICE=NAME."))
    return 0


def cmd_install_app(cfg: Config, out: Console) -> int:
    from .app.bundle import APP_PATH, InstallError, install_app

    try:
        done = install_app(cfg.home)
    except InstallError as e:
        out.error(str(e))
        return 1
    for line in done:
        print(f"  {line}")
    print(f"FRIDAY.app is in {APP_PATH.parent}. Open it from Spotlight (⌘Space, type FRIDAY) or with:")
    print(f'  open "{APP_PATH}"')
    print("The first time, macOS asks to let FRIDAY use the microphone and the screen; for clicking and typing,")
    print("open ✨ > Permissions… and turn FRIDAY on. ✨ > Start at Login starts her when you log in.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = _config(args)
    out = Console(cfg.name)
    command = args.command or "listen"
    try:
        if command == "doctor":
            from .doctor import run_doctor

            return run_doctor(cfg)
        if command == "mcp":
            from .mcp import run

            return run(cfg)
        if command == "voices":
            return cmd_voices()
        if command == "say":
            return cmd_say(cfg, args.text, out)
        if command == "chat":
            return cmd_chat(cfg, args.text, out)
        if command == "app":
            from .app.run import run_app

            return run_app(cfg, out)
        if command == "install-app":
            return cmd_install_app(cfg, out)
        if command in {"do", "look"}:
            return cmd_screen(cfg, args.text, out, look=command == "look")
        if command == "instructions":
            return cmd_instructions(cfg, args)
        if command == "memory":
            return cmd_memory(cfg, args.action)
        return cmd_listen(cfg, args, out)
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
