"""Settings: defaults < .env file < SKIPPER_* environment variables < command-line flags.

Settings saved before 0.15, under his former name (FRIDAY_*, in ~/.friday), still work: the names are
read when no SKIPPER_* one is set, and the folder moves to ~/.skipper the first time he starts.

Keys are read from the environment when they are needed and never written
anywhere. A `.env` in the current folder (or in SKIPPER_HOME) is loaded into
the environment at start, without overriding variables that are already set.
"""

from __future__ import annotations

import os
import platform
import subprocess
import sys
from dataclasses import dataclass, field, fields
from pathlib import Path

from .wake import DEFAULT_WAKE_WORD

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
    "sarvam": "SARVAM_API_KEY",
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


# `--tts` values without a sound: on screen, or in the terminal only
ON_SCREEN = {"screen", "caption", "captions", "subtitles"}
NO_VOICE = ON_SCREEN | {"off", "none", "text", "print"}


def panel_voice(cfg: "Config") -> str:
    """The voice the panel answers with (Settings > Responses and Voice), as a --tts value; "off" for none.
    "screen", the default, is the Mac's own voice there: the panel shows every reply anyway."""
    if (cfg.responses or "automatic").lower() == "silent":
        return "off"
    vendor = split_spec(cfg.tts)[0]
    return "system" if vendor in ON_SCREEN else "off" if vendor in NO_VOICE else cfg.tts


def system_name() -> str:
    return {"Darwin": "macOS", "Windows": "Windows", "Linux": "Linux"}.get(platform.system(), platform.system())


PREFIX = "SKIPPER_"
OLD_PREFIX = "FRIDAY_"  # his name before 0.15
HOME = "~/.skipper"
OLD_HOME = "~/.friday"


def setting(name: str, default: str = "") -> str:
    """SKIPPER_<name> from the environment, else FRIDAY_<name> as saved before 0.15, else `default`."""
    for prefix in (PREFIX, OLD_PREFIX):
        value = os.environ.get(prefix + name, "")
        if value:
            return value
    return default


def default_home() -> Path:
    return Path(setting("HOME", HOME)).expanduser()


def move_old_home(new: str | Path = HOME, old: str | Path = OLD_HOME, environ=None) -> str:
    """Move his folder from its name before 0.15 (~/.friday) to ~/.skipper, once: your settings, memory,
    notes and instructions come along. Nothing happens if a folder is set by name (SKIPPER_HOME), if
    ~/.skipper is already there, or if there's no old folder. Returns what was done ("" for nothing)."""
    environ = os.environ if environ is None else environ
    if environ.get(PREFIX + "HOME") or environ.get(OLD_PREFIX + "HOME"):
        return ""
    new, old = Path(new).expanduser(), Path(old).expanduser()
    if new.exists() or new.is_symlink() or old.is_symlink() or not old.is_dir():
        return ""
    try:
        old.rename(new)
    except OSError:
        return ""
    return f"Moved your settings, memory and notes from {old} to {new} (SKIPPER's folder since 0.15)."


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
    # Who he is and who you are
    name: str = "Skipper"
    title: str = "Boss"  # how he addresses you
    wake_word: str = DEFAULT_WAKE_WORD  # "Rohit, open Notes"; Settings > Wake word
    # The brain: vendor:model. chatgpt = your ChatGPT plan through the Codex CLI (no API key);
    # openai[:model] = an OpenAI API key; also anthropic, groq, openrouter, gemini, ollama, lmstudio, demo
    model: str = "chatgpt"
    codex_args: str = ""  # extra flags for `codex exec`, e.g. "-p fast" for a Codex profile
    speed: str = "default"  # default | fastest (ChatGPT thinks less before answering)
    effort: str = "low"  # Claude only: low | medium | high. Low keeps spoken replies quick.
    # His voice: system | openai[:voice] | elevenlabs:<voice id> | sarvam[:speaker] | off
    tts: str = "screen"  # his replies as text on screen; system / openai / elevenlabs to hear them
    voice: str = ""  # system voice name (macOS: Rishi, Indian English, if installed), or the OpenAI voice
    rate: int = 0  # words per minute for the system voice, 0 = its default
    # Your voice: auto (Whisper on this Mac if installed, else OpenAI) | mlx[:model] | openai[:model] |
    # groq[:model] | sarvam (Hindi, Marathi and other Indian languages) | local:<whisper size>
    stt: str = "auto"
    language: str = ""  # the language you speak: ISO code such as mr, hi, en; empty = auto (any language)
    reply_language: str = "en"  # the language he answers in: en (English, whatever you speak), same, or a code
    # Acting on the computer
    actions: bool = True
    dry_run: bool = False
    # Screen control: off | guide (look and point, never click) | dry-run | live (click and type) |
    # full (Full access: click and type without asking, except before paying, sending, accepting terms,
    # security settings and what can't be undone; he never presses Submit, in any mode)
    control: str = "guide"
    mouse_speed: str = "fast"  # fast | slow (a visible glide you can follow)
    takeover: str = "wait"  # wait: when you move the mouse or type in another app he waits, and carries on once
    #                        you've been still for a moment (as Skydive does) | stop: he stops. Esc twice always stops.
    pointer: str = "keep"  # keep: press buttons and fill fields without moving your pointer, when he can | move
    # The panel (`skipper app`)
    shortcut: str = "ctrl+space"  # opens the panel from any app
    hands_free: str = "off"  # on | off: SKIPPER.app listens for the wake word all the time, on this Mac only
    listen_while_working: str = "on"  # on | off: while he works, "stop" or "Rohit, ..." stops or redirects him,
    #                                   and you can answer his questions by voice
    act_while_talking: str = "on"  # on | off: read your words as you speak, and open the app you name before you finish
    keep_focus: str = "off"  # on | off: while he works, the keyboard stays in his bar so you can type to him;
    #                          his own keys go straight to the app he is using (⌃Space moves it either way)
    bridge: str = "off"  # on | off: Claude Code (or another program on this Mac) can hand his tasks through
    #                      `skipper mcp`; only you answer his questions (bridge.py)
    full_access_apps: str = ""  # Full access only in these apps (comma-separated names); elsewhere he asks first.
    #                             Empty: everywhere (#8)
    checker: str = "on"  # on | off: with Full access, after he has read a page or a mail, a second brain that sees
    #                      only your request checks each action he'd take without asking (#8, screen/checker.py)
    tone: str = "default"  # default | warm | brief | formal: how he sounds, on either brain (#24)
    mode: str = ""  # what you're busy with: "Job hunt", "Study", "Game dev", or one of your own (modes.py, #24)
    private: str = "off"  # on | off: Private mode: he remembers nothing new, and your remembered facts aren't sent
    #                       to the brain (#12)
    sounds: str = "on"  # on | off: four short sounds (listening, heard you, needs you, done) (Q18)
    text_size: str = "normal"  # normal | large | larger: what he says in the panel (Q16)
    narrate: str = "key"  # key | every: in Live and Full access, speak only the steps that matter, or all (#10)
    suggest: str = "some"  # off | some | often: a next step when a task ends, never while you're idle (#16)
    pauses: str = "wait"  # wait | answer: pause mid-sentence and he waits for the rest, or answers what he has (#14)
    responses: str = "automatic"  # automatic | spoken | silent, as Siri's: in the panel, automatic answers aloud
    #                               when you speak and on screen only when you type
    spoken_replies: str = "short"  # short | all: with a voice, the panel shows the whole reply and he reads out
    #                                the first sentences, or everything (#14)
    ring: str = "on"  # on | off: before each click, a ring on the control with what he'll do, for a moment (Q14)
    journal: str = "on"  # on | off: keep journal.jsonl in his folder, every step he takes, so you can ask
    #                      "what did you do today?" and "undo that" (journal.py). Never leaves your computer.
    # Conversation
    history_turns: int = 12
    follow_up_s: float = 8.0  # after he answers, talk again within this many seconds without the wake word
    home: Path = field(default_factory=default_home)

    @classmethod
    def load(cls, **overrides) -> "Config":
        load_dotenv(Path.cwd() / ".env", default_home() / ".env")
        cfg = cls()
        for f in fields(cls):
            env = setting(f.name.upper())
            if env:
                setattr(cfg, f.name, _coerce(f.name, env, getattr(cfg, f.name)))
        for key, value in overrides.items():
            if value is not None:
                setattr(cfg, key, value)
        cfg.home = Path(cfg.home).expanduser()
        return cfg

    @staticmethod
    def api_key(vendor: str) -> str | None:
        """The environment (or a .env file) first, then your login Keychain (`skipper key set <vendor>`, #18)."""
        env = KEY_ENV.get(vendor)
        if not env:
            return None
        return os.environ.get(env) or keychain_key(env)


# API keys kept in your login Keychain (#18): typed by you into `security`'s own prompt, never in a file
KEYCHAIN_SERVICE = "SKIPPER"
SECURITY = "/usr/bin/security"
_security = subprocess.run  # swapped out in tests: they never touch your Keychain
_keychain: dict[str, str | None] = {}


def keychain_key(env: str) -> str | None:
    """The key saved under `env` (OPENAI_API_KEY, ...), read once per run; None if there isn't one."""
    if sys.platform != "darwin":
        return None
    if env not in _keychain:
        try:
            r = _security([SECURITY, "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", env, "-w"],
                          capture_output=True, text=True, timeout=5)
            _keychain[env] = (r.stdout.strip() or None) if r.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            _keychain[env] = None
    return _keychain[env]


def keychain_set_command(env: str) -> list[str]:
    """`security` asks for the key itself, in your Terminal (-w last), so it never passes through SKIPPER."""
    return [SECURITY, "add-generic-password", "-U", "-s", KEYCHAIN_SERVICE, "-a", env, "-l", f"SKIPPER {env}", "-w"]


def keychain_remove(env: str) -> bool:
    _keychain.pop(env, None)
    try:
        r = _security([SECURITY, "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", env],
                      capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0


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
