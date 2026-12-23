"""Instant answers: a small grammar matched before any model call.

Common requests are answered in
about a millisecond, with no model, no network and no key, and their commands
go through the same gate as the model's. Anything longer or more complex
("open Safari and search for flights", "what time is it in Tokyo") returns
None and goes to the model.

    what time is it | what's the date | what day is it
    hi | hello | good morning ...
    open <app or site>          volume up|down|<n> | mute | unmute
    set a timer for <duration>  battery | how much battery is left
    search (for) <query>        play <something> on youtube
    stop | quiet | never mind   goodbye | go to sleep
"""

from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field

from .durations import parse_duration, say_duration


@dataclass
class Instant:
    reply: str = ""
    actions: list[str] = field(default_factory=list)
    stop: bool = False  # stop talking, say nothing
    exit: bool = False  # end the session


# Words that make "open X" a task for the model rather than an instant command.
_TASKY = re.compile(r"\b(and|then|in|into|on|onto|to|with|for|from|at|about|after|before|so|that|which|if)\b|[,;:]", re.I)

_TIME = re.compile(r"^(?:what(?:'s| is) the time|what time is it|tell me the time|(?:the )?time(?: please)?|got the time)(?: now| right now)?$")
_DATE = re.compile(r"^(?:what(?:'s| is) (?:the date|today(?:'s date)?)|what day is (?:it|today)|today's date|(?:the )?date)(?: today)?$")
_HELLO = re.compile(r"^(?:hi|hello|hey|hey there|yo|good (?:morning|afternoon|evening)|you there|are you there|wake up)$")
_HOW = re.compile(r"^(?:how are you|how are you doing|how's it going|what's up)$")
_THANKS = re.compile(r"^(?:thanks|thank you|thanks a lot|thank you so much|cheers|nice|great|perfect|good job)$")
_STOP = re.compile(r"^(?:stop|stop it|quiet|be quiet|silence|shut up|enough|that's enough|never ?mind|cancel|hush)$")
_EXIT = re.compile(r"^(?:goodbye|good ?bye|bye|bye bye|good night|go to sleep|power down|exit|quit|that's all)$")
_OPEN = re.compile(r"^(?:open|launch|start|fire up)\s+(?:up\s+)?(.+)$")
_VOL_STEP = re.compile(r"^(?:turn (?:the )?volume|volume|turn it) (up|down)$|^(louder|quieter|softer)$")
_VOL_SET = re.compile(r"^(?:set (?:the )?)?volume (?:to )?(\d{1,3})(?: ?%| percent)?$")
_MUTE = re.compile(r"^(mute|unmute)(?: (?:the )?(?:sound|audio|volume|computer))?$")
_TIMER = re.compile(
    r"^(?:set |start )?(?:a |an )?(?:timer|countdown) (?:for )?(.+)$|^(?:set |start )?(?:a |an )?(.+?) timer(?: for (.+))?$"
)
_BATTERY = re.compile(r"^(?:(?:what(?:'s| is) (?:my |the )?)?battery(?: level| status| percentage| life)?|how much battery(?: do i have| is left| have i got)?(?: left)?)$")
_SEARCH = re.compile(r"^(?:search|google|look up)(?: the web)?(?: for)? (.+)$")
# A web address in it ("look up the total on localhost:8765/orders"): something to read on that page, not a search
_ADDRESS = re.compile(r"localhost|https?://|\b[\w-]+\.(?:com|in|org|net|io|dev|app|co)\b|:\d{2,5}\b")
_YOUTUBE = re.compile(r"^(?:play (.+?) on youtube|youtube (.+)|search youtube for (.+))$")

_POLITE = re.compile(r"^(?:please |can you |could you |would you |will you |kindly )+|(?: please| for me| now)+$")


def _normalize(text: str, wake_word: str) -> str:
    t = text.lower().strip()
    t = t.replace("’", "'")
    t = re.sub(rf"^(?:(?:hey|ok|okay|hi|yo)\s+)?{re.escape(wake_word.lower())}\b[\s,.!?]*", "", t)
    t = re.sub(rf"[\s,]*\b{re.escape(wake_word.lower())}$", "", t)
    t = t.strip(" .!?,")
    for _ in range(2):
        t = _POLITE.sub("", t).strip(" .!?,")
    return " ".join(t.split())


def _clock(now: time.struct_time) -> str:
    hour = now.tm_hour % 12 or 12
    suffix = "AM" if now.tm_hour < 12 else "PM"
    return f"{hour}:{now.tm_min:02d} {suffix}" if now.tm_min else f"{hour} {suffix}"


def _ordinal(n: int) -> str:
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _part_of_day(hour: int) -> str:
    return "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening"


def match(text: str, title: str = "Boss", wake_word: str = "friday", now: float | None = None) -> Instant | None:
    t = _normalize(text, wake_word)
    lt = time.localtime(time.time() if now is None else now)
    pick = random.choice

    if _TIME.match(t):
        return Instant(f"It's {_clock(lt)}, {title}.")
    if _DATE.match(t):
        return Instant(f"It's {time.strftime('%A', lt)}, the {_ordinal(lt.tm_mday)} of {time.strftime('%B', lt)}.")
    if _HELLO.match(t):
        return Instant(pick([f"Good {_part_of_day(lt.tm_hour)}, {title}. What do you need?", f"Right here, {title}.", "At your service."]))
    if _HOW.match(t):
        return Instant(pick(["All systems green. What can I do for you?", f"Running smoothly, {title}. You?"]))
    if _THANKS.match(t):
        return Instant(pick([f"Anytime, {title}.", "Happy to help.", "That's what I'm here for."]))
    if _STOP.match(t):
        return Instant(stop=True)
    if _EXIT.match(t):
        return Instant(pick([f"Powering down. Call me if you need me, {title}.", f"Signing off, {title}."]), exit=True)
    if m := _VOL_SET.match(t):
        level = min(100, int(m.group(1)))
        return Instant(f"Volume at {level} percent.", [f"volume {level}"])
    if m := _VOL_STEP.match(t):
        step = m.group(1) or {"louder": "up"}.get(m.group(2), "down")
        return Instant("", [f"volume {step}"])
    if m := _MUTE.match(t):
        return Instant("Muted." if m.group(1) == "mute" else "Sound's back on.", [f"volume {m.group(1)}"])
    if (m := _TIMER.match(t)) and (parsed := parse_duration(m.group(1) or m.group(2) or "")):
        seconds, label = parsed[0], (m.group(3) or parsed[1]).strip()
        if len(label) <= 40 and not re.search(r"\b(and|then)\b", label):
            named = f" for {label}" if label else ""
            return Instant(f"Timer set for {say_duration(seconds)}{named}.", [f"timer {seconds}s {label}".strip()])
    if _BATTERY.match(t):
        return Instant("", ["battery"])
    if m := _YOUTUBE.match(t):
        query = next(g for g in m.groups() if g)
        if not re.search(r"\b(and|then)\b", query):
            return Instant(pick(["On it.", "Pulling it up on YouTube."]), [f"youtube {query}"])
    if m := _SEARCH.match(t):
        query = m.group(1)
        # "look up X and put it in a note" is a task for the screen: anything more than a search goes to the model
        if not re.search(r"\b(and|then)\b", query) and not _ADDRESS.search(query) and len(query) <= 120:
            return Instant(f"Searching for {query}.", [f"search {query}"])
    if m := _OPEN.match(t):
        target = re.sub(r"^(?:the|my)\s+", "", m.group(1)).strip()
        target = re.sub(r"\s+(?:app|application)$", "", target)
        if target and len(target) <= 40 and not _TASKY.search(target):
            name = target if "." in target else target.title()
            return Instant(pick([f"Opening {name}.", f"{name}, coming up.", "On it."]), [f"open_app {name}"])
    return None
