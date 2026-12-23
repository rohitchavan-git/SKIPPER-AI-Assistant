"""`friday doctor`: what is set up, what is missing, and how to fix it. Sends nothing."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import subprocess
import sys

from .config import KEY_ENV, Config, split_spec
from .console import dim, green, red, yellow


def _line(ok: bool | None, label: str, detail: str = "", fix: str = "") -> None:
    mark = green("✓") if ok else (yellow("•") if ok is None else red("✗"))
    print(f" {mark} {label}{dim(' — ' + detail) if detail else ''}")
    if fix and not ok:
        print(f"     {dim('fix:')} {fix}")


def _claude_signed_in() -> bool:
    if not shutil.which("ant"):
        return False
    try:
        out = subprocess.run(["ant", "auth", "status"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "(active)" in out


def run_doctor(cfg: Config) -> int:
    problems = 0
    print(f"FRIDAY doctor  ({platform.system()} {platform.machine()}, Python {sys.version.split()[0]})\n")

    # Brain
    vendor, model = split_spec(cfg.model)
    print("Brain")
    if vendor in {"chatgpt", "codex"}:
        from .providers.chatgpt import codex_signed_in, find_codex

        exe = find_codex()
        if not exe:
            _line(False, f"model {cfg.model}", "the Codex CLI isn't installed",
                  "curl -fsSL https://chatgpt.com/codex/install.sh | sh   then: codex login")
            problems += 1
        else:
            ok = codex_signed_in(exe)
            _line(ok, f"model {cfg.model}", "your ChatGPT plan, through the Codex CLI" if ok else "not signed in",
                  "codex login   (signs in with your ChatGPT account in the browser)")
            problems += not ok
    elif vendor in {"claude-code", "claudecode", "cc"}:
        from .providers.claude_code import find_claude, signed_in, version_of

        exe = find_claude()
        if not exe:
            _line(False, f"model {cfg.model}", "Claude Code isn't installed",
                  "curl -fsSL https://claude.ai/install.sh | bash   then: claude auth login")
            problems += 1
        else:
            ok = signed_in(exe)
            version = ".".join(map(str, version_of(exe)))
            how = (f"your Claude plan, through Claude Code {version}" if ok else
                   "not signed in" if ok is False else f"Claude Code {version} is too old to say if it's signed in")
            _line(ok is not False, f"model {cfg.model}", how,
                  f"{exe} auth login   (signs in with your Claude account in the browser)")
            problems += ok is False
    elif vendor in {"anthropic", "claude"}:
        has_key = bool(cfg.api_key("anthropic"))
        signed_in = not has_key and _claude_signed_in()
        ok = has_key or signed_in
        how = "ANTHROPIC_API_KEY is set" if has_key else ("signed in with ant" if signed_in else "no credentials")
        _line(ok, f"model {cfg.model}", how,
              "brew install anthropics/tap/ant && ant auth login   (or set ANTHROPIC_API_KEY; or try --demo)")
        problems += not ok
    elif vendor in {"demo", "fake"}:
        _line(True, "model demo", "scripted replies, no key needed")
    else:
        env = KEY_ENV.get(vendor)
        ok = env is None or bool(cfg.api_key(vendor))
        _line(ok, f"model {cfg.model}", f"{env} {'set' if ok else 'missing'}" if env else "local server, no key",
              f"set {env} in .env" if env else "")
        problems += not ok

    # Voice
    print("\nReplies (on-screen text or a voice)")
    try:
        from .speech.tts import create_engine

        engine = create_engine(cfg, on_error=lambda m: None)
        _line(True, cfg.tts, engine.describe())  # type: ignore[attr-defined]
        if platform.system() == "Darwin" and split_spec(cfg.tts)[0] == "system":
            from .speech.tts import mac_voices, voice_base

            names = {voice_base(n) for n, _ in mac_voices()}
            if "Moira" not in names and not cfg.voice:
                _line(None, "Moira (Irish voice) not installed",
                      "System Settings > Accessibility > Spoken Content > System voice > Manage Voices")
    except Exception as e:
        _line(False, cfg.tts, str(e), "use --tts screen or system, or set the key for the voice you picked")
        problems += 1

    # Ears
    print("\nEars (speech to text, for `friday listen`)")
    svendor, smodel = split_spec(cfg.stt)
    from .speech.stt import mlx_available

    if svendor == "auto":
        if mlx_available():
            svendor = "mlx"
        elif cfg.api_key("openai"):
            svendor = "openai"
        else:
            svendor = "local"
    if svendor == "mlx":
        ok = mlx_available()
        _line(ok, "mlx (Whisper on this Mac)", "Hindi, Marathi, English and ~100 more, no key, nothing leaves the Mac"
              if ok else "needs an Apple silicon Mac and the voice extra",
              "pip install 'friday-assistant[voice]'")
    elif svendor in {"local", "whisper", "whisper-local"}:
        ok = importlib.util.find_spec("faster_whisper") is not None
        _line(ok, cfg.stt, "on this computer, no key" if ok else "faster-whisper not installed",
              "pip install 'friday-assistant[local-stt]'")
    else:
        env = KEY_ENV.get(svendor)
        ok = bool(env and cfg.api_key(svendor))
        _line(ok, cfg.stt, f"{env} {'set' if ok else 'missing'}" if env else "unknown engine",
              f"set {env}, or use --stt local:base (no key)" if env else "use openai:, groq: or local:")
    stt_ok = ok
    try:
        import sounddevice as sd  # noqa: F401

        from .speech.mic import input_device_name

        name = input_device_name()
        _line(bool(name), "microphone", name or "no input device found",
              "plug in or allow a microphone (macOS: System Settings > Privacy & Security > Microphone, for your terminal)")
        mic_ok = bool(name)
    except Exception:
        _line(False, "microphone", "sounddevice not installed", "pip install 'friday-assistant[voice]'")
        mic_ok = False

    print("\nScreen (for `friday do` and `friday look`)")
    screen_ok = _screen_checks(cfg)

    print("\nData")
    _line(True, str(cfg.home), "memory.json, notes.md")
    _line(True, "actions", "off" if not cfg.actions else ("dry run" if cfg.dry_run else "on"))
    _line(True, "custom instructions", "set" if (cfg.home / "instructions.md").exists() else "none (friday instructions)")

    print("\nClaude Code (the bridge)")
    on = (cfg.bridge or "off").lower() == "on"
    _line(True if on else None, f"bridge {cfg.bridge}",
          "Claude Code can hand her tasks; only you answer her questions" if on
          else "off: turn on \"Claude Code can ask her\" in her settings to use it")
    from .mcp import add_command

    _line(None, "add her to Claude Code", add_command())

    print()
    if problems:
        print(red("Fix the ✗ items above to talk to her.") + dim("  `friday --demo chat` works with nothing set up."))
    elif not (stt_ok and mic_ok):
        print(yellow("Ready for `friday chat` (type, she speaks). Fix the ears to use `friday listen`."))
    elif not screen_ok:
        print(yellow("Ready to talk. Fix the screen items to let her see and use your apps."))
    else:
        print(green("All set. Run `friday` and say her name."))
    return 1 if problems else 0


def _screen_checks(cfg: Config) -> bool:
    """Pillow, then the three macOS permissions. Returns True when the chosen control level can work."""
    from .screen.agent import control_mode

    mode = control_mode(cfg)
    takeover = ("moving the mouse or typing elsewhere makes her wait for you" if cfg.takeover != "stop"
                else "moving the mouse stops her")
    _line(True, f"control {mode}", {
        "off": "she never looks at the screen",
        "guide": "she looks and points, never clicks (--control live to let her act)",
        "dry-run": "she prints her first step instead of doing it",
        "live": f"she clicks, types and scrolls; Esc twice stops her, {takeover}",
        "full": "Full access: she acts without asking first, except before paying, what can't be "
                "undone, and sending once she has read a page or a mail; "
                f"Esc twice stops her, {takeover}",
    }[mode])
    if mode == "off":
        return True
    ok = importlib.util.find_spec("PIL") is not None
    _line(ok, "Pillow", "resizes screenshots" if ok else "missing", "pip install pillow")
    if platform.system() != "Darwin":
        _line(False, "screen control", "macOS only for now; Windows and Linux are planned")
        return False
    from .screen import macos

    where = "System Settings > Privacy & Security > {}: turn on your terminal app, then restart it"
    rec = macos.can_record_screen()
    _line(rec, "Screen Recording", "she can see your windows" if rec else "not allowed",
          where.format("Screen & System Audio Recording"))
    ok = ok and rec
    if mode in {"live", "full"}:
        acc = macos.can_control()
        _line(acc, "Accessibility", "she can click and type" if acc else "not allowed", where.format("Accessibility"))
        keys = macos.can_listen_keys()
        _line(keys or None, "Input Monitoring", "Esc twice stops her" if keys else
              "not allowed: Esc twice won't stop her (Ctrl+C and Stop still do)", where.format("Input Monitoring"))
        ok = ok and acc
    return ok
