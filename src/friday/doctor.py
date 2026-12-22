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
    if vendor in {"anthropic", "claude"}:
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
    print("\nVoice (text to speech)")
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
        _line(False, cfg.tts, str(e), "use --tts system, or set the key for the voice you picked")
        problems += 1

    # Ears
    print("\nEars (speech to text, for `friday listen`)")
    svendor, smodel = split_spec(cfg.stt)
    if svendor in {"local", "whisper", "whisper-local"}:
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

    print("\nData")
    _line(True, str(cfg.home), "memory.json, notes.md")
    _line(True, "actions", "off" if not cfg.actions else ("dry run" if cfg.dry_run else "on"))

    print()
    if problems:
        print(red("Fix the ✗ items above to talk to her.") + dim("  `friday --demo chat` works with nothing set up."))
    elif not (stt_ok and mic_ok):
        print(yellow("Ready for `friday chat` (type, she speaks). Fix the ears to use `friday listen`."))
    else:
        print(green("All set. Run `friday` and say her name."))
    return 1 if problems else 0
