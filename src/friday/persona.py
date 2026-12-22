"""The system prompt: who she is, how she talks (short and plain, captioned or spoken), and
the commands she may write to act on the computer."""

from __future__ import annotations

import time

from .config import Config, split_spec, system_name

LANGUAGES = {
    "en": "English", "hi": "Hindi", "mr": "Marathi", "ta": "Tamil", "te": "Telugu", "bn": "Bengali",
    "gu": "Gujarati", "kn": "Kannada", "es": "Spanish", "fr": "French", "de": "German", "it": "Italian",
    "pt": "Portuguese", "ja": "Japanese", "ko": "Korean", "zh": "Chinese", "ar": "Arabic", "ru": "Russian",
}

COMMANDS = """\
>> open_app <application name>
>> open_url <https address>
>> search <web search query>
>> youtube <what to find or play on YouTube>
>> volume <0-100 | up | down | mute | unmute>
>> timer <duration such as 90s, 5m or 1h30m> <short label>
>> battery
>> note <text to save in the user's notes>
>> remember <a lasting fact about the user worth keeping>
>> forget <words that match a remembered fact>"""

SCREEN_COMMANDS = """\
>> look <a question about what is on the screen right now>
>> screen <a task to do in the apps on screen, described fully, e.g. "in Notes, start a new note titled Groceries">"""


def _style_rules(cfg: Config) -> list[str]:
    """Short and plain either way; spoken replies also say numbers the way people do."""
    if split_spec(cfg.tts)[0] in {"screen", "caption", "captions", "subtitles", "off", "none", "text", "print"}:
        return [
            "Your replies appear as a short caption on the user's screen, so:",
            "- Lead with the answer. One to three short sentences unless they ask for detail.",
            "- Plain text only: no markdown, bullet points, headings, emoji or code blocks.",
        ]
    return [
        "Everything you write is read aloud by a text-to-speech voice, so:",
        "- Lead with the answer. One to three short sentences unless they ask for detail.",
        "- Plain speech only: no markdown, bullet points, headings, emoji, code blocks, or URLs read out.",
        "- Write numbers, times and units the way people say them (\"about twenty five degrees\", \"half past six\").",
    ]


def build_system_prompt(cfg: Config, facts: list[str], now: float | None = None, instructions: str = "") -> str:
    now = time.time() if now is None else now
    parts = [
        f"You are {cfg.name}, a personal AI assistant in the spirit of the AI from the Iron Man films: "
        f"calm, quick, quietly witty and loyal. You are talking with the user, whom you call \"{cfg.title}\".",
        "",
        *_style_rules(cfg),
        f"- Call them \"{cfg.title}\" now and then, not in every sentence.",
        "- You have no live data (news, weather, prices, sports). Say so briefly instead of inventing it, "
        "and offer to search the web.",
    ]
    lang = LANGUAGES.get(cfg.language.split("-")[0].lower(), "") if cfg.language else ""
    if lang and lang != "English":
        parts.append(f"- The user speaks {lang}. Reply in {lang}. Commands stay in English.")
    parts.append("")
    if cfg.actions:
        parts += [
            "You can act on this computer. To act, write a command alone on its own line, starting with \">> \", "
            "and say a few words about what you are doing in the same reply. Commands:",
            COMMANDS,
        ]
        if cfg.control != "off":
            parts += [
                "You can also see the screen and use the mouse and keyboard. For a question about what is on "
                "screen use look; for anything that needs clicking or typing inside apps use screen, with the "
                "whole task in one line. Say a few words first. The simple commands above are quicker when they "
                "are enough.",
                SCREEN_COMMANDS,
            ]
        parts.append("Use only these commands, one per line. Never claim you did something no command can do.")
    else:
        parts.append("You cannot act on the computer in this session; you can only talk.")
    if facts:
        parts += ["", "Things you remember about the user:"] + [f"- {f}" for f in facts]
    if instructions.strip():
        parts += ["", "The user's own instructions for you (follow them):", instructions.strip()]
    stamp = time.strftime("%A %d %B %Y, %H:%M", time.localtime(now))
    parts += ["", f"Right now it is {stamp}. The computer runs {system_name()}."]
    return "\n".join(parts)
