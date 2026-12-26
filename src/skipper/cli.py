"""Command line.

  skipper                       hands-free: say "Rohit, ..." (falls back to chat without a microphone)
  skipper listen [--ptt] [--no-wake] [--barge-in]
  skipper app                   the panel: a floating bar you open with ⌃Space, type or talk to (macOS)
  skipper install-app           make SKIPPER.app, to open him like any Mac app (Spotlight, at login)
  skipper chat ["one question"] type to him, he replies on screen
  skipper do "task"             he does it on screen (with --control live or full; guide mode points)
  skipper look ["question"]     he looks at the screen and answers
  skipper instructions ["..."]  show or set your standing instructions (--clear to remove)
  skipper about ["..."]         show or set who you are, so his answers fit (--clear to remove)
  skipper modes [set|remove]    Job hunt, Study, Game dev, or your own (#24)
  skipper style [learn|use|share|clear]   your way of writing, for what he writes for you (#24)
  skipper memory [reset|export] show what he remembers (and who asked), forget it all, or export it
  skipper routines [add|remove|resume]   requests he runs on his own at a time you choose (#25)
  skipper jobs [set|resume|biodata|tailor|applied]   your details, résumé and list for job applications (#22)
  skipper suggestions [reset]   next steps he offers when a task ends: what you've turned off, or bring it back
  skipper key [set|remove] <vendor>      keep an API key in your login Keychain, not a file (#18)
  skipper prepared              what he prepared in the background, only reading (#16)
  skipper activity              what's coming up, and today's tasks with their steps (#11)
  skipper journal [--days N]    what he did today, step by step (--clear starts a new journal)
  skipper undo [N]              take back his last step, or step N of the journal
  skipper say "text"            hear his voice
  skipper voices                list the system voices
  skipper doctor                check the setup
  skipper brains [install|signin chatgpt|claude-code]   his brains: installed? signed in? (Q8)
  skipper update                upgrade him with uv, and say what changed (Q10)
  skipper --demo chat           everything, with no key and no network
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

from . import __version__
from .config import Config, move_old_home
from .console import Console, dim


def _options() -> argparse.ArgumentParser:
    # SUPPRESS: an option given before the command ("skipper --demo chat") must not be
    # reset by the subcommand's own copy of it.
    p = argparse.ArgumentParser(add_help=False, argument_default=argparse.SUPPRESS)
    g = p.add_argument_group("brain and voice")
    g.add_argument("--model", help="chatgpt (your ChatGPT plan, default), claude-code (your Claude plan), openai[:model] (API key), "
                                    "ollama:llama3.2 ...")
    g.add_argument("--demo", action="store_true", help="scripted replies: no key, no network")
    g.add_argument("--effort", choices=["low", "medium", "high"], help="Claude thinking effort (default low)")
    g.add_argument("--tts", help="how he replies: screen (text on screen, the default) | system | "
                   "openai[:voice] | elevenlabs[:voice id] | sarvam[:speaker] (spoken) | off (terminal only)")
    g.add_argument("--voice", help="voice name (macOS: Rishi, Daniel, Aman, Samantha...; OpenAI: ash, onyx, coral...)")
    g.add_argument("--rate", type=int, help="speaking rate in words per minute (system voice)")
    g.add_argument("--stt", help="speech to text: auto (default) | mlx[:turbo|small] (on this Mac, any language) "
                                 "| openai[:model] | groq[:model] | sarvam (Hindi, Marathi) | local[:size]")
    g.add_argument("--language", help="your language: an ISO code (en, hi, mr, es...) or hinglish (default: auto)")
    g.add_argument("--reply-language", dest="reply_language",
                   help="the language he answers in: en (default, whatever you speak), same (the language you "
                        "speak), or a code (hi, mr, hinglish...)")
    g = p.add_argument_group("persona and actions")
    g.add_argument("--name", help="his name (default Skipper)")
    g.add_argument("--title", help="what he calls you (default Boss)")
    g.add_argument("--wake-word", dest="wake_word", help="word that gets his attention (default: rohit)")
    g.add_argument("--no-actions", dest="actions", action="store_false", help="talk only, never touch the computer")
    g.add_argument("--dry-run", dest="dry_run", action="store_true", help="print commands instead of running them")
    g = p.add_argument_group("screen")
    g.add_argument("--control", choices=["off", "guide", "dry-run", "live", "full"],
                   help="off | guide: look and point (default) | dry-run: print the first step | live: click and "
                        "type, asking before sending or deleting | full: Full access, acts without asking (still "
                        "asks before paying, sending, accepting terms, security settings and what can't be "
                        "undone; never presses Submit)")
    g.add_argument("--mouse-speed", dest="mouse_speed", choices=["fast", "slow"], help="slow: a glide you can follow")
    g.add_argument("--pointer", choices=["keep", "move"],
                   help="keep (default): press buttons without moving your pointer, when he can; move: every click moves it")
    return p


def build_parser() -> argparse.ArgumentParser:
    opts = _options()
    parser = argparse.ArgumentParser(
        prog="skipper", parents=[opts], description="A personal assistant on ChatGPT that sees your screen and replies on screen.",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n", 2)[2],
    )
    parser.add_argument("--version", action="version", version=f"skipper {__version__}")
    sub = parser.add_subparsers(dest="command")
    listen = sub.add_parser("listen", parents=[opts], help="hands-free voice mode (default)")
    listen.add_argument("--ptt", action="store_true", help="push to talk: press Enter, then speak")
    listen.add_argument("--no-wake", dest="wake", action="store_false", help="no wake word: every sentence is for him")
    listen.add_argument("--barge-in", action="store_true", help="talk over him to interrupt (use headphones)")
    app = sub.add_parser("app", parents=[opts], help="the panel: open it with ctrl+space, type or talk (macOS)")
    app.add_argument("--here", action="store_true",
                     help="run the panel from this terminal, even when SKIPPER.app is installed")
    sub.add_parser("install-app", parents=[opts], help="make ~/Applications/SKIPPER.app (macOS)")
    chat = sub.add_parser("chat", parents=[opts], help="type to him; he replies on screen")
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
    ab = sub.add_parser("about", parents=[opts], help="who you are, in your words, so his answers fit")
    ab.add_argument("text", nargs="*")
    ab.add_argument("--clear", action="store_true", help="remove it")
    md = sub.add_parser("modes", parents=[opts], help="Job hunt, Study, Game dev, and your own")
    md.add_argument("action", nargs="?", choices=["list", "set", "remove"], default="list")
    md.add_argument("name", nargs="?", default="")
    md.add_argument("lines", nargs="*", help="set: how he should help in that mode")
    st = sub.add_parser("style", parents=[opts], help="your way of writing, for what he writes for you")
    st.add_argument("action", nargs="?", choices=["show", "learn", "use", "share", "clear"], default="show")
    st.add_argument("files", nargs="*", help="learn: things you wrote; use: a style file; share: where to save a copy")
    ky = sub.add_parser("key", parents=[opts], help="keep an API key in your login Keychain instead of a file")
    ky.add_argument("action", nargs="?", choices=["list", "set", "remove"], default="list")
    ky.add_argument("vendor", nargs="?", default="", help="openai, anthropic, groq, openrouter, gemini, elevenlabs, sarvam")
    rt = sub.add_parser("routines", parents=[opts], help="requests he runs on his own at a time you choose")
    rt.add_argument("action", nargs="?", choices=["list", "add", "remove", "resume"], default="list")
    rt.add_argument("rest", nargs="*", help="add: HH:MM \"request\"; remove / resume: its number")
    rt.add_argument("--days", default="daily", help="daily, weekdays, weekends, or mon,wed,fri")
    rt.add_argument("--ask", action="store_true", help="ask first each time")
    rt.add_argument("--app", default="", help="run when this app opens (once a day) instead of at a time")
    rt.add_argument("--folder", default="", help="run when a new file lands in this folder, like ~/Downloads")
    jb = sub.add_parser("jobs", parents=[opts], help="job applications: your details, your résumé, where you've applied")
    jb.add_argument("action", nargs="?", choices=["show", "set", "resume", "biodata", "tailor", "applied"], default="show")
    jb.add_argument("rest", nargs="*", help="set: FIELD VALUE; resume: FILE; tailor: a text file with the posting; "
                    "applied: COMPANY ROLE")
    sg = sub.add_parser("suggestions", parents=[opts], help="next steps he offers when a task ends: what's off")
    sg.add_argument("action", nargs="?", choices=["list", "reset"], default="list")
    mem = sub.add_parser("memory", parents=[opts], help="show what he remembers, or reset it")
    mem.add_argument("action", nargs="?", choices=["show", "reset", "export"], default="show")
    sub.add_parser("prepared", parents=[opts], help="what he prepared in the background, from the last three days")
    sub.add_parser("activity", parents=[opts], help="what's coming up, and today's tasks with their steps")
    jr = sub.add_parser("journal", parents=[opts], help="what he did today, step by step, and what can be taken back")
    jr.add_argument("--days", type=int, default=1, help="the last N days instead of today")
    jr.add_argument("--clear", action="store_true", help="start a new journal (the old one is kept as .bak)")
    un = sub.add_parser("undo", parents=[opts], help="take back his last step, or step N of `skipper journal`")
    un.add_argument("number", nargs="?", type=int)
    sub.add_parser("mcp", parents=[opts], help="let Claude Code hand his tasks (an MCP server; run it in a "
                   "terminal to see how to set it up)")
    sub.add_parser("voices", parents=[opts], help="list the system voices")
    sub.add_parser("doctor", parents=[opts], help="check what is set up and what is missing")
    br = sub.add_parser("brains", parents=[opts], help="ChatGPT and Claude: installed? signed in? install or sign in")
    br.add_argument("action", nargs="?", choices=["install", "signin"])
    br.add_argument("brain", nargs="?", choices=["chatgpt", "claude-code"])
    sub.add_parser("update", parents=[opts], help="upgrade SKIPPER with uv, and say what changed")
    return parser


_FIELDS = ("model", "effort", "tts", "voice", "rate", "stt", "language", "reply_language", "name", "title", "wake_word", "actions",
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
    He has just asked the question (printed, and spoken or captioned), so only the prompt is printed."""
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
        print(f"Saved. He will follow these from now on ({memory.instructions_path}).")
        return 0
    current = memory.instructions()
    print(current or dim('No instructions yet. Set some: skipper instructions "Keep answers under two sentences."'))
    return 0


def cmd_about(cfg: Config, text: list[str], clear: bool) -> int:
    """Who you are, in your words (#24)."""
    from .memory import Memory

    memory = Memory(cfg.home)
    if clear or text:
        left = memory.set_about("" if clear else " ".join(text))
        print("Removed." if clear else "Not saved: it looks like it has a card, ID or bank number, or a code in it."
              if left else "Saved. He'll keep it in mind.")
        return 1 if left else 0
    print(memory.about() or dim('Nothing yet. Tell him: skipper about "I\'m a Java developer in Pune."'))
    return 0


def cmd_modes(cfg: Config, action: str, name: str, lines: list[str]) -> int:
    """Modes (#24): list them, make your own, or change what one says."""
    from .modes import BUILT_IN, ModeError, Modes

    modes = Modes(cfg.home)
    if action == "set":
        try:
            print(f"Saved. Say \u201c{modes.set(name, ' '.join(lines))} mode\u201d, or choose it in Settings > Mode.")
        except ModeError as e:
            print(f"Couldn't: {e}.")
            return 1
        return 0
    if action == "remove":
        gone = modes.remove(name)
        print("Removed." if gone else "You haven't made a mode with that name.")
        return 0 if gone else 1
    now = modes.find(cfg.mode)
    for known, said in modes.all().items():
        mark = "  (on)" if known == now else ""
        print(f"  {known}{mark}" + dim(f"  {said}" + ("" if known in BUILT_IN else "  (yours)")))
    print(dim('Make one: skipper modes set "Exam prep" "Quiz me, one question at a time."'))
    return 0


def cmd_style(cfg: Config, action: str, files: list[str], out: Console) -> int:
    """Your writing style (#24): learn it from files, show it, share it, or use someone's."""
    from pathlib import Path

    from .prepare import CantRead, file_text
    from .providers import ProviderError, create_provider
    from .style import Style, StyleError

    style = Style(cfg.home)
    if action == "clear":
        print("Removed." if style.clear() else "There was none.")
        return 0
    if action == "show":
        print(style.text() or dim("None yet. Learn it from things you wrote: skipper style learn letter.docx mails.txt"))
        return 0
    if not files:
        print("Which file?")
        return 2
    try:
        if action == "learn":
            if (cfg.private or "off").lower() == "on":
                raise StyleError("Private mode is on")
            sample = "\n\n".join(file_text(Path(f).expanduser()) for f in files)
            print("Your writing goes to the brain once, to be described.")
            print(style.learn(create_provider(cfg), sample))
        elif action == "use":
            kept, dropped = style.use(Path(files[0]))
            print(kept + (dim(f"\n({dropped} lines left out: they didn't only say how writing sounds)") if dropped else ""))
        else:
            print(f"Saved a copy to share: {style.share(Path(files[0]))}")
    except (StyleError, CantRead, ProviderError, OSError) as e:
        print(f"Couldn't: {e}.")
        return 1
    return 0


def cmd_key(action: str, vendor: str, run=subprocess.run) -> int:
    """API keys in your login Keychain (#18). The key is typed into `security`'s own prompt, never shown."""
    from .config import KEY_ENV, keychain_key, keychain_remove, keychain_set_command

    vendors = sorted(v for v, env in KEY_ENV.items() if env)
    if action == "list":
        for v in vendors:
            env = KEY_ENV[v]
            where = "environment or .env" if os.environ.get(env) else "Keychain" if keychain_key(env) else "-"
            print(f"  {v:<11} {env:<20} {where}")
        print(dim("Add one: skipper key set openai   (macOS asks for the key; it's never shown or kept in a file)"))
        return 0
    if vendor not in vendors:
        print(f"Which key? One of: {', '.join(vendors)}")
        return 2
    env = KEY_ENV[vendor]
    if action == "remove":
        print(f"Removed {env} from your Keychain." if keychain_remove(env) else f"No {env} in your Keychain.")
        return 0
    if sys.platform != "darwin":
        print("The Keychain is on the Mac. Put the key in ~/.skipper/.env instead.")
        return 1
    print(f"Paste your {vendor} key when macOS asks for it (twice). It isn't shown as you type.")
    code = run(keychain_set_command(env)).returncode
    print(f"Saved {env} in your login Keychain." if code == 0 else "Nothing was saved.")
    if code == 0 and os.environ.get(env):
        print(dim(f"{env} is also set in your environment or .env, and that one is used first: remove it there."))
    return code


def cmd_routines(cfg: Config, action: str, rest: list[str], days: str = "daily", ask: bool = False,
                 app: str = "", folder: str = "") -> int:
    """Routines (#25): list them, add one, remove or resume one by its number."""
    from .routines import RoutineError, Routines

    routines = Routines(cfg.home)
    try:
        if action == "add" and (app or folder):
            if not rest:
                print("Usage: skipper routines add --app Zoom \"turn on Do Not Disturb\" [--ask]\n"
                      "       skipper routines add --folder ~/Downloads \"move PDFs into Documents/PDFs\"")
                return 2
            r = routines.add("", "daily", " ".join(rest), ask, app, folder)
            print(f"Added: {r.describe()}")
            return 0
        if action == "add":
            if len(rest) < 2:
                print("Usage: skipper routines add 08:00 \"give me my morning brief\" [--days weekdays] [--ask]")
                return 2
            r = routines.add(rest[0], days, " ".join(rest[1:]), ask)
            print(f"Added: {r.describe()}")
            return 0
        if action in {"remove", "resume"}:
            r = routines.remove(" ".join(rest)) if action == "remove" else routines.resume(" ".join(rest))
            print((f"Removed: {r.describe()}" if action == "remove" else f"Resumed: {r.describe()}") if r
                  else "No routine like that. `skipper routines` lists them, numbered.")
            return 0 if r else 1
    except RoutineError as e:
        print(f"Couldn't: {e}.")
        return 2
    listed = routines.all()
    if not listed:
        print(dim("No routines yet. Try: skipper routines add 08:00 \"give me my morning brief\" --days weekdays"))
    for i, r in enumerate(listed, 1):
        print(f"  {i}. {r.describe()}")
    if listed:
        print(dim("They run while SKIPPER.app is open. Remove one: skipper routines remove <number>"))
    return 0


def cmd_jobs(cfg: Config, action: str, rest: list[str], out: Console) -> int:
    """Job applications (#22): show or set your details, read in your résumé, tailor it, list where you've applied."""
    from pathlib import Path

    from .jobs import FIELDS, PERSONAL, JobError, Jobs, tailor

    jobs = Jobs(cfg.home)
    usage = {"set": 'skipper jobs set notice "60 days"', "resume": "skipper jobs resume ~/Documents/Resume.pdf",
             "tailor": "skipper jobs tailor posting.txt"}
    if action in usage and len(rest) < (2 if action == "set" else 1):
        print(f"Usage: {usage[action]}")
        if action == "set":
            print(dim("Fields: " + ", ".join(FIELDS)))
            print(dim("Only for a biodata: " + ", ".join(PERSONAL)))
        return 2
    try:
        if action == "set":
            key, kept, _before = jobs.set(rest[0], " ".join(rest[1:]))
            print(f"{({**FIELDS, **PERSONAL})[key]}: {kept}")
        elif action == "resume":
            n = jobs.import_resume(Path(rest[0]))
            print(f"Read {n} words into {jobs.resume_path}. Check it there: tailored résumés use only what it says.")
        elif action == "biodata":
            path, missing = jobs.save_biodata()
            print(f"Saved: {path}")
            if missing:
                print(f"Not in it, because it isn't saved: {', '.join(missing)}")
        elif action == "tailor":
            from .providers import ProviderError, create_provider

            if not jobs.resume():
                raise JobError(f"I need your résumé first: {usage['resume']}")
            posting = Path(rest[0]).expanduser().read_text(encoding="utf-8", errors="replace")
            try:
                made = tailor(create_provider(cfg), jobs.resume(), posting)
            except ProviderError as e:
                out.error(str(e))
                return 1
            print(f"Saved in {jobs.save_tailored(made)}")
            if made.check:
                print(f"Check these, they aren't in your résumé: {', '.join(made.check)}")
        elif action == "applied" and rest:
            entry, new = jobs.add_applied(rest[0], " ".join(rest[1:]))
            print(("Added: " if new else "Already there: ") + entry.describe())
        elif action == "applied":
            for a in jobs.applied():
                print(f"  {a.describe()}")
            if not jobs.applied():
                print(dim('Nothing yet. Add one: skipper jobs applied "Acme" "Java Developer"'))
        else:
            profile = jobs.profile()
            for key, label in FIELDS.items():
                print(f"  {key:<13} {profile.get(key) or dim('-  ' + label)}")
            personal = jobs.personal()
            print(dim("Only for a biodata, never sent or put in a form:"))
            for key, label in PERSONAL.items():
                print(f"  {key:<13} {personal.get(key) or dim('-  ' + label)}")
            print(dim(f"Résumé text: {'saved' if jobs.resume() else 'none yet (' + usage['resume'] + ')'}. "
                      f"Set a detail: {usage['set']}"))
    except (JobError, OSError) as e:
        print(f"Couldn't: {e}.")
        return 1
    return 0


def cmd_suggestions(cfg: Config, action: str) -> int:
    """Help at the right moment (#16): how often, which kinds you turned off or rested, and bringing them back."""
    from datetime import datetime

    from .suggest import LEVELS, Suggestions

    store = Suggestions(cfg.home)
    if action == "reset":
        n = store.reset()
        print(f"Brought back {n} kind{'' if n == 1 else 's'} of next step." if n else "Nothing was turned off.")
        return 0
    level = cfg.suggest if cfg.suggest in LEVELS else "some"
    names = {"off": "Quiet (never)", "some": "Now and then (at most one every 20 minutes, four a day)",
             "often": "Chatty (after any task that has one)"}
    print(f"Next steps when a task ends: {names[level]}. Change it in Settings > Suggestions.")
    never, resting = store.turned_off(datetime.now())
    for kind in never:
        print(f"  never: {kind}")
    for kind, until in sorted(resting.items()):
        print(f"  resting until {until}: {kind}")
    if never or resting:
        print(dim("Bring them back: skipper suggestions reset"))
    return 0


def cmd_memory(cfg: Config, action: str) -> int:
    from .memory import Memory

    memory = Memory(cfg.home)
    if action == "reset":
        n = memory.reset()
        print(f"Forgot {n} thing{'s' if n != 1 else ''}." + (dim(f" A copy is in {memory.path}.bak") if n else ""))
        return 0
    if action == "export":  # everything, with where it came from, to keep or move (#12)
        print(memory.export())
        return 0
    import time

    entries = memory.entries()
    if not entries:
        print(dim("He doesn't remember anything about you yet."))
    for e in entries:
        when = time.strftime("%d %b %Y", time.localtime(e.when)) if e.when else ""
        about = ", ".join(x for x in (e.project and f"for {e.project}", e.source, when) if x)
        print(f"  • {e.text}" + (dim(f"  ({about})") if about else ""))
    if entries:
        print(dim("Forget one: say \"forget <words>\", or use Memory… in the menu bar icon."))
    return 0


def cmd_prepared(cfg: Config) -> int:
    """What he prepared in the background (#16), the newest last."""
    import time

    from .prepare import Preparer

    items = Preparer(cfg.home, None, None).items  # type: ignore[arg-type]  # only the list: nothing is prepared here
    for p in items:
        print(dim(f"{time.strftime('%d %b, %H:%M', time.localtime(p.t))}  {p.request}"))
        print(f"{p.text}\n")
    if not items:
        print(dim("He has nothing prepared. Ask him: \"get a summary of my notes ready\"."))
    return 0


def cmd_activity(cfg: Config) -> int:
    """The Activity window, in a terminal (#11). What the app is doing now, and its timers, are only in the app."""
    from .activity import Activity, as_text, coming_up, finished
    from .journal import Journal

    lines = as_text(Activity(None, tuple(coming_up(cfg.home)), tuple(finished(Journal(cfg.home)))))
    print("\n".join(lines) if lines else dim("Nothing coming up, and he hasn't done anything yet today."))
    return 0


def cmd_journal(cfg: Config, days: int, clear: bool) -> int:
    """What he did, numbered for `skipper undo N`: today by default, or the last `days` days."""
    import time

    from .journal import Journal

    journal = Journal(cfg.home)
    if clear:
        n = journal.clear()
        print(f"Started a new journal ({n} step{'s' if n != 1 else ''} before)."
              + (dim(f" The old one is in {journal.path}.bak") if n else ""))
        return 0
    steps = journal.today() if days <= 1 else journal.steps(since=time.time() - days * 86400)
    if not steps:
        print(dim("He hasn't done anything yet today." if days <= 1 else f"Nothing in the last {days} days."))
        return 0
    undone = journal.undone(steps)
    day = ""
    for i, step in enumerate(steps, 1):
        lt = time.localtime(step.t)
        if time.strftime("%d %b", lt) != day:
            day = time.strftime("%d %b", lt)
            print(dim(day))
        mark = dim("  (taken back)") if step.id in undone else dim("  ↶ skipper undo " + str(i)) if step.undo else ""
        by = dim(f"  for {step.by}") if step.by else ""
        print(f"  {i:>3}  {time.strftime('%H:%M', lt)}  {step.line}{by}{mark}")
    return 0


def cmd_undo(cfg: Config, number: int | None) -> int:
    """Take back his last step, or step N of today's `skipper journal`."""
    from .actions import Actions
    from .journal import Journal
    from .languages import PHRASES, phrase
    from .memory import Memory

    journal = Journal(cfg.home)
    steps = journal.today()
    undone = journal.undone(steps)
    if number is None:
        step = journal.last(since=0)
    elif 1 <= number <= len(steps):
        step = steps[number - 1]
    else:
        print(f"Today's journal has {len(steps)} step{'s' if len(steps) != 1 else ''}: `skipper journal` lists them.")
        return 1
    if step is None:
        print(phrase("nothing_to_undo", "en", title=cfg.title))
        return 0
    if step.undid or step.id in undone:
        print(f"Already taken back: {step.what}.")
        return 1
    actions = Actions(Memory(cfg.home), say=print, log=lambda _line: None, title=cfg.title)
    actions.journal = journal
    ok, why = actions.undo(step)
    if ok:
        print(phrase("undid", "en", what=step.what))
        return 0
    if why == "screen":
        print(f"I did that on your screen, and can't take it back from here: {step.what}.")
    else:
        key = f"cant_undo_{why}"
        print(phrase(key if key in PHRASES else "cant_undo_other", "en", what=step.what))
    if number is None:
        print(dim("`skipper journal` shows which steps can be taken back (↶), for `skipper undo N`."))
    return 1


def cmd_brains(action: str | None, which: str | None) -> int:
    """His brains: what's installed and signed in; install or sign in with the vendor's own command (Q8)."""
    import subprocess

    from .app.brains import INSTALL, check

    brains = check()
    if not action:
        for b in brains:
            step = {"install": f"   skipper brains install {b.key}", "sign in": f"   skipper brains signin {b.key}"}
            print(f"{b.name}: {b.status}" + dim(step.get(b.next_step, "")))
        print(dim("SKIPPER never reads your sign-in: each tool keeps its own."))
        return 0
    if not which:
        print("Which brain: chatgpt or claude-code?")
        return 2
    brain = next(b for b in brains if b.key == which)
    if action == "install":
        if brain.path:
            print(f"{brain.name} is already installed ({brain.path}).")
            return 0
        print(f"The official install command for {brain.name}:\n\n  {INSTALL[which]}\n")
        if input("Run it now? [y/N] ").strip().lower() not in {"y", "yes"}:
            return 1
        return subprocess.run(["/bin/sh", "-c", INSTALL[which]]).returncode
    if not brain.path:
        print(f"{brain.name} isn't installed yet: skipper brains install {which}")
        return 1
    argv = [brain.path, "login"] if which == "chatgpt" else [brain.path, "auth", "login"]
    return subprocess.run(argv).returncode


def cmd_update() -> int:
    """Upgrade with uv, refresh SKIPPER.app (its launcher stays, so do your permissions), say what changed."""
    import sys as _sys

    from .app.updates import changes_file, upgrade, whats_new

    print("Checking for a newer SKIPPER…")
    result = upgrade(_sys.executable)
    if not result.ok:
        print(f"Couldn't update: {result.detail}")
        return 1
    if not result.changed:
        print(f"You have the newest SKIPPER ({result.before or 'this version'}).")
        return 0
    print(f"Updated: {result.before} → {result.after}.")
    try:
        new = whats_new(changes_file().read_text(encoding="utf-8"), result.before, result.after)
    except OSError:
        new = []
    for line in new:
        print(f"  • {line}")
    print(dim("Restart SKIPPER.app (menu bar icon > Quit, then open it) to use the new version."))
    return 0


def cmd_chat(cfg: Config, text: list[str], out: Console) -> int:
    assistant, speaker = _make_assistant(cfg, out)
    if assistant is None:
        return 2
    if text:
        try:
            assistant.handle(" ".join(text))
            if assistant.preparer.going():  # "get a summary of X ready": it would end with this command
                assistant.preparer.wait()
                assistant.show_prepared()
            speaker.wait()
        except KeyboardInterrupt:
            speaker.stop()
        return 0
    out.info(f"{cfg.name} ({assistant.provider.name}, voice: {speaker.engine.describe()}). "  # type: ignore[attr-defined]
             "Type and press Enter. Ctrl+C stops him talking; Ctrl+D or 'bye' quits.")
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
    """Load the speech model in the background while he says hello, so your first command
    isn't slow (the first time ever, this is also when it downloads, ~460 MB)."""
    import threading

    load = getattr(stt, "load", None)
    if load is None:
        return

    def run() -> None:
        try:
            load()
        except Exception as e:  # he says so when you speak; here, only a note
            out.warn(f"speech model didn't load yet: {e}")

    threading.Thread(target=run, name="skipper-stt-load", daemon=True).start()


def cmd_listen(cfg: Config, args: argparse.Namespace, out: Console) -> int:
    from .listen import run_listen
    from .speech.mic import MicUnavailable, Microphone  # noqa: F401
    from .speech.stt import STTError, create_stt

    try:
        import sounddevice  # noqa: F401
    except Exception:
        out.warn("No microphone support (pip install 'skipper-ai-assistant[voice]'), so: chat mode. Type to him.")
        return cmd_chat(cfg, [], out)
    try:
        stt = create_stt(cfg)
    except STTError as e:
        out.error(f"Can't listen: {e}")
        out.info("Falling back to chat mode. Type to him.")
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

    from .speech.tts import MAC_VOICES, mac_voices, voice_base

    if platform.system() != "Darwin":
        print("On Linux: espeak-ng --voices.  On Windows: Settings > Time & language > Speech.")
        return 0
    voices = mac_voices()
    names = {voice_base(n) for n, _ in voices}
    usual = next((v for v in MAC_VOICES if v in names), "")
    for name, locale in voices:
        tag = "  ← his usual voice" if voice_base(name) == usual else ""
        if locale.startswith("en") or locale.startswith("hi"):
            print(f"  {name:<28} {locale}{tag}")
    print(dim(f"\n{len(voices)} voices in all (`say -v ?`). Use one with --voice NAME or SKIPPER_VOICE=NAME."))
    return 0


def cmd_install_app(cfg: Config, out: Console) -> int:
    from .app.bundle import APP_PATH, OLD_APP_PATH, OLD_LAUNCH_CONF, OLD_LOGIN_AGENT, InstallError, install_app

    try:  # FRIDAY.app, from before 0.15, goes to the Trash
        done = install_app(cfg.home, old=OLD_APP_PATH, old_agent=OLD_LOGIN_AGENT, old_conf=OLD_LAUNCH_CONF)
    except InstallError as e:
        out.error(str(e))
        return 1
    for line in done:
        print(f"  {line}")
    print(f"SKIPPER.app is in {APP_PATH.parent}. Open it from Spotlight (⌘Space, type SKIPPER) or with:")
    print(f'  open "{APP_PATH}"')
    print("The first time, macOS asks to let SKIPPER use the microphone and the screen; for clicking and typing,")
    print("open his menu bar icon > Permissions… and turn SKIPPER on. Start at Login, in the same menu, "
          "starts him when you log in.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    moved = move_old_home()  # ~/.friday, from before 0.15: before the settings in it are read
    if moved:
        print(moved, file=sys.stderr)  # never stdout: `skipper mcp` speaks JSON there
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
            from .app.bundle import installed_app, open_installed

            if not args.here and open_installed(installed_app()):
                out.info("Opened SKIPPER.app, so macOS gives the permissions to SKIPPER, not this terminal. "
                         "`skipper app --here` runs him from the terminal instead.")
                return 0
            from .app.run import run_app

            return run_app(cfg, out)
        if command == "install-app":
            return cmd_install_app(cfg, out)
        if command in {"do", "look"}:
            return cmd_screen(cfg, args.text, out, look=command == "look")
        if command == "instructions":
            return cmd_instructions(cfg, args)
        if command == "about":
            return cmd_about(cfg, args.text, args.clear)
        if command == "modes":
            return cmd_modes(cfg, args.action, args.name, args.lines)
        if command == "style":
            return cmd_style(cfg, args.action, args.files, out)
        if command == "key":
            return cmd_key(args.action, args.vendor)
        if command == "routines":
            return cmd_routines(cfg, args.action, args.rest, args.days, args.ask, args.app, args.folder)
        if command == "memory":
            return cmd_memory(cfg, args.action)
        if command == "jobs":
            return cmd_jobs(cfg, args.action, args.rest, out)
        if command == "suggestions":
            return cmd_suggestions(cfg, args.action)
        if command == "prepared":
            return cmd_prepared(cfg)
        if command == "activity":
            return cmd_activity(cfg)
        if command == "journal":
            return cmd_journal(cfg, args.days, args.clear)
        if command == "brains":
            return cmd_brains(args.action, args.brain)
        if command == "update":
            return cmd_update()
        if command == "undo":
            return cmd_undo(cfg, args.number)
        return cmd_listen(cfg, args, out)
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
