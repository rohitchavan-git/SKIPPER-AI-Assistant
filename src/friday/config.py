"""Settings: defaults < .env file < FRIDAY_* environment variables < command-line flags.

Keys are read from the environment when they are needed and never written
anywhere. A `.env` in the current folder (or in FRIDAY_HOME) is loaded into
the environment at start, without overriding variables that are already set.
"""

from __future__ import annotations

import os
import platform
from dataclasses import dataclass, field, fields
from pathlib import Path

# vendor -> the environment variable that holds its key (None: no key needed)
KEY_ENV = {
    "chatgpt": None,  # your ChatGPT plan, signed in with `codex login`
    "codex": None,
    "claude-code": None,  # your Claude plan, signed in with `claude auth login`
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
    "ollama": None,
    "lmstudio": None,
    "demo": None,
    "local": None,
    "system": None,
}


def split_spec(spec: str) -> tuple[str, str]:
    """'openai:gpt-6.3-astra' -> ('openai', 'gpt-6.3-astra'); 'chatgpt' -> ('chatgpt', '')."""
    vendor, _, rest = spec.strip().partition(":")
    return vendor.lower(), rest.strip()


def system_name() -> str:
    return {"Darwin": "macOS", "Windows": "Windows", "Linux": "Linux"}.get(platform.system(), platform.system())


def default_home() -> Path:
    return Path(os.environ.get("FRIDAY_HOME", "~/.friday")).expanduser()


def load_dotenv(*paths: Path) -> list[Path]:
    """Minimal .env reader: KEY=value lines, # comments, optional quotes.
    Variables already in the environment win. Returns the files it read."""
    loaded = []
    for path in paths:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().removeprefix("export ").strip()
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            elif " #" in value:
                value = value.split(" #", 1)[0].rstrip()
            if key and value and key not in os.environ:
                os.environ[key] = value
        loaded.append(path)
    return loaded


@dataclass
class Config:
    # Who she is and who you are
    name: str = "Friday"
    title: str = "Boss"  # how she addresses you
    wake_word: str = "friday"
    # The brain: vendor:model. chatgpt = your ChatGPT plan through the Codex CLI (no API key);
    # openai[:model] = an OpenAI API key; also anthropic, groq, openrouter, gemini, ollama, lmstudio, demo
    model: str = "chatgpt"
    codex_args: str = ""  # extra flags for `codex exec`, e.g. "-p fast" for a Codex profile
    speed: str = "default"  # default | fastest (ChatGPT thinks less before answering)
    effort: str = "low"  # Claude only: low | medium | high. Low keeps spoken replies quick.
    # Her voice: system | openai[:voice] | elevenlabs:<voice id> | off
    tts: str = "screen"  # her replies as text on screen; system / openai / elevenlabs to hear them
    voice: str = ""  # system voice name (macOS: Moira is Irish), or the OpenAI voice
    rate: int = 0  # words per minute for the system voice, 0 = its default
    # Your voice: auto (Whisper on this Mac if installed, else OpenAI) | mlx[:model] | openai[:model] |
    # groq[:model] | local:<whisper size>
    stt: str = "auto"
    language: str = ""  # ISO code such as mr, hi, en; empty = auto: she answers in the language you use
    # Acting on the computer
    actions: bool = True
    dry_run: bool = False
    # Screen control: off | guide (look and point, never click) | dry-run | live (click and type) |
    # full (Full access: click and type without asking, except before paying, what can't be undone, and
    # sending once she has read a page or a mail; she never presses Submit, in any mode)
    control: str = "guide"
    mouse_speed: str = "fast"  # fast | slow (a visible glide you can follow)
    takeover: str = "wait"  # wait: when you move the mouse or type in another app she waits, and carries on once
    #                        you've been still for a moment (as Skydive does) | stop: she stops. Esc twice always stops.
    pointer: str = "keep"  # keep: press buttons and fill fields without moving your pointer, when she can | move
    # The panel (`friday app`)
    shortcut: str = "ctrl+space"  # opens the panel from any app
    listen_while_working: str = "on"  # on | off: while she works, "stop" or "Friday, ..." stops or redirects her,
    #                                   and you can answer her questions by voice
    act_while_talking: str = "on"  # on | off: read your words as you speak, and open the app you name before you finish
    keep_focus: str = "off"  # on | off: while she works, the keyboard stays in her bar so you can type to her;
    #                          her own keys go straight to the app she is using (⌃Space moves it either way)
    bridge: str = "off"  # on | off: Claude Code (or another program on this Mac) can hand her tasks through
    #                      `friday mcp`; only you answer her questions (bridge.py)
    # Conversation
    history_turns: int = 12
    follow_up_s: float = 8.0  # after she answers, talk again within this many seconds without the wake word
    home: Path = field(default_factory=default_home)

    @classmethod
    def load(cls, **overrides) -> "Config":
        load_dotenv(Path.cwd() / ".env", default_home() / ".env")
        cfg = cls()
        for f in fields(cls):
            env = os.environ.get(f"FRIDAY_{f.name.upper()}")
            if env is not None and env != "":
                setattr(cfg, f.name, _coerce(f.name, env, getattr(cfg, f.name)))
        for key, value in overrides.items():
            if value is not None:
                setattr(cfg, key, value)
        cfg.home = Path(cfg.home).expanduser()
        return cfg

    @staticmethod
    def api_key(vendor: str) -> str | None:
        env = KEY_ENV.get(vendor)
        return os.environ.get(env) if env else None


def _coerce(name: str, raw: str, current):
    if isinstance(current, bool):
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(current, int):
        return int(raw)
    if isinstance(current, float):
        return float(raw)
    if isinstance(current, Path):
        return Path(raw)
    return raw
