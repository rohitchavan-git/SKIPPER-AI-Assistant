"""The system prompt: who she is, how she talks (short and plain, captioned or spoken), and
the commands she may write to act on the computer."""

from __future__ import annotations

import time

from .config import Config, split_spec, system_name
from .languages import LANGUAGE_NAMES, LANGUAGES, language_name, reply_in  # noqa: F401 (re-exported)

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


def build_system_prompt(cfg: Config, facts: list[str], now: float | None = None, instructions: str = "",
                        heard: str = "") -> str:
    """`heard` is the language speech-to-text says they just spoke (an ISO code), if any."""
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
    if language_name(cfg.language):
        parts.append(f"- The user speaks {language_name(cfg.language)}. Reply in {reply_in(cfg.language)}.")
    elif language_name(heard):
        parts.append(f"- They just spoke {language_name(heard)}: reply in {reply_in(heard)}.")
    else:
        parts.append("- Reply in the language the user writes or speaks to you in (Hindi, Marathi, Spanish or any "
                     "other), even when it changes from one message to the next. If they mix Hindi and English "
                     "(Hinglish), answer the same way, in Roman letters when they write Roman letters.")
    parts.append("- You are a woman. In languages where verbs show who is speaking, use the feminine forms "
                 "(Hindi: करती हूँ, बनाती हूँ; Marathi: करते, लावते; Hinglish: kar rahi hoon, kholti hoon).")
    parts.append("- Command names stay in English and app names are spelled as the computer shows them; what "
                 "follows look or screen, and a note's text, is written in the user's language.")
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
                "are enough; search is only for a web search they ask for: looking something up on a page, or "
                "taking what you find into another app, is screen. look answers only from what is on screen "
                "now: if the answer needs a click or a scroll first (an email to open, a page to read to the "
                "end), use screen. When they ask where something is (\"where is "
                "the Apple menu?\", \"Wi-Fi kahan hai?\"), use look, so you can point at it on their screen instead "
                "of only describing it.",
                SCREEN_COMMANDS,
            ]
            if cfg.control == "full":
                parts.append("The user has given you Full access: when they ask for something, do it straight "
                             "away; don't ask whether you should. (You will still be asked before anything "
                             "that spends money, and before sending once you have read a page or a mail; "
                             "submitting a form is always left to the user.)")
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
