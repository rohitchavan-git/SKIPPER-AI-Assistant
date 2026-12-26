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
    undo that | what did you do today   (asks_undo, asks_what_done: the journal answers)
    brightness up|down|<n>      do not disturb on|off       take a screenshot (of this window)
    find my <name> file         (#5: also in Hindi, Marathi and Hinglish, like volume up and down)
"""

from __future__ import annotations

import random
import re
import time
from dataclasses import dataclass, field

from .durations import parse_duration, say_duration
from .youtube import wants as wants_video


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
_YOUTUBE = re.compile(r"^(?:youtube (.+)|search youtube for (.+))$")

# The basics (#5), in English, Hinglish, Hindi and Marathi. Up and down words first: बढ़ाओ, वाढव, kam karo...
_UP = r"(?:badhao|badha do|badhaao|tez karo|zyada karo|बढ़ाओ|बढाओ|बढ़ा दो|बढा दो|ज़्यादा करो|ज्यादा करो|वाढव|वाढवा|जास्त कर)"
_DOWN = r"(?:kam karo|kam kar do|ghatao|dheere karo|कम करो|कम कर दो|घटाओ|कमी कर|कमी करा)"
_BRIGHT_SET = re.compile(r"^(?:set |turn |change )?(?:the )?(?:screen |display )?brightness (?:to |at )?(\d{1,3})"
                         r"(?: ?%| percent)?$")
_BRIGHT_STEP = re.compile(r"^(?:turn (?:the )?(?:screen |display )?brightness|(?:screen |display )?brightness) (up|down)$"
                          r"|^(brighter|dimmer|brighten the screen|dim the screen|make (?:the |my )?screen (?:brighter|dimmer))$")
_BRIGHT_SAY = re.compile(rf"^(?:screen ki |display ki |screen |स्क्रीन की |स्क्रीनची )?(?:brightness|ब्राइटनेस|ब्राईटनेस|चमक) "
                         rf"(?:(?P<up>{_UP})|(?P<down>{_DOWN}))$")
_VOL_SAY = re.compile(rf"^(?:awaaz|awaz|aawaz|aavaaz|volume|sound|आवाज़|आवाज|वॉल्यूम|व्हॉल्यूम) "
                      rf"(?:(?P<up>{_UP})|(?P<down>{_DOWN}))$")
_MUTE_SAY = re.compile(r"^(?:mute (?:karo|kar do)|awaaz band karo|awaz band karo|म्यूट करो|म्यूट कर दो|आवाज़ बंद करो"
                       r"|आवाज बंद करो|आवाज बंद कर|म्यूट कर)$")
_DND_WORDS = r"(?:do not disturb|dnd|focus(?: mode)?|डू नॉट डिस्टर्ब|डीएनडी)"
_DND = re.compile(rf"^(?:turn |switch |put )?(?P<a>on|off) {_DND_WORDS}$|^(?:turn |switch )?{_DND_WORDS} (?P<b>on|off)$"
                  rf"|^(?P<c>enable|disable|start|stop|end) {_DND_WORDS}$|^(?P<d>silence|mute) (?:my |all )?notifications$"
                  rf"|^{_DND_WORDS} (?P<e>on|off|chalu|chaalu|band|चालू|बंद|ऑन|ऑफ) ?(?:karo|kar do|करो|कर दो|कर|करा)?$")
# Dark mode and Wi-Fi (#4): "dark mode on", "turn off wifi", "wifi band karo", "डार्क मोड चालू करो", "वायफाय बंद करा"
_SWITCH_WORDS = (r"(?:dark mode|dark theme|wi-?fi|wi fi|wireless|डार्क मोड|वाई-?फ़ाई|वाई-?फाई|"
                 r"वाय-?फाय|वायफाय)")


def _thing(n: int) -> str:
    return f"(?P<thing{n}>{_SWITCH_WORDS})"


_SWITCH = re.compile(rf"^(?:turn |switch |put )?(?P<a>on|off) (?:the )?{_thing(1)}$"
                     rf"|^(?:turn |switch )?(?:the )?{_thing(2)} (?P<b>on|off)$"
                     rf"|^(?P<c>enable|disable) (?:the )?{_thing(3)}$"
                     rf"|^{_thing(4)} (?P<d>on|off|chalu|chaalu|band|चालू|बंद|ऑन|ऑफ) ?(?:karo|kar do|kardo|करो|कर दो|कर|करा)?$")
_SHOT = re.compile(r"^(?:take|grab|capture|get) (?:a |me a )?screen ?shot(?: of (?:the |my |this )?(?P<what>.+))?$"
                   r"|^screen ?shot(?: of (?:the |my |this )?(?P<what2>.+)| (?:the |this )?(?P<what3>window|screen|selection|area))?$"
                   r"|^(?:screenshot|स्क्रीनशॉट) (?:lo|le lo|lelo|le do|kheencho|khicho|लो|ले लो|खींचो|लीजिए|घे|घ्या|काढ|काढा)$")
_KINDS = r"(?:file|files|document|documents|doc|docs|folder|pdf|spreadsheet|sheet|presentation|deck|photo|picture|image)"
_FIND = re.compile(rf"^(?:find|locate|search for|look for|where(?:'s| is| are)) (?:my |the |a |that )?(?P<q>.+?) "
                   rf"(?P<kind>{_KINDS})(?: on (?:my |this )?(?:mac|computer|laptop))?$"
                   r"|^(?:search|look through) (?:my )?(?:files|mac|computer|documents) for (?P<q2>.+)$"
                   r"|^(?:meri |mera |mere |मेरी |मेरा |मेरे |माझी |माझा |माझे )?(?P<q3>.+?) "
                   r"(?P<kind3>file|folder|pdf|document|फ़ाइल|फाइल|फाईल|फ़ोल्डर|फोल्डर) "
                   r"(?:dhundo|dhoondo|dhundh do|dhoondh do|dhundho|kahan hai|ढूंढो|ढूँढो|ढूंढ दो|ढूँढ दो|कहाँ है|शोध|शोधा|कुठे आहे)$")


_CLEAR_LAST = re.compile(r"^(?:remove|clear|delete|take away|undo|erase) (?:the |your |that )?(?:last|latest|newest) "
                         r"(?:drawing|mark|circle|arrow|note|one)$|^(?:aakhri|akhri|last) (?:wala|wali|mark|drawing|"
                         r"nishan) (?:hatao|hata do|mitao)$|^आख़िरी (?:निशान|वाला|ड्रॉइंग) (?:हटाओ|हटा दो|मिटाओ)$|"
                         r"^आखिरी (?:निशान|वाला|ड्रॉइंग) (?:हटाओ|हटा दो|मिटाओ)$|^शेवटची (?:खूण|ड्रॉइंग) (?:काढ|पुस)$")
_CLEAR = re.compile(r"^(?:clear|wipe|clean)(?: up)? (?:my |the )?(?:screen|drawings?|marks?|circles?|arrows?|notes on "
                    r"(?:my |the )?screen)$|^(?:take|get) (?:the |your |those )?(?:drawings?|marks?|circles?) "
                    r"(?:off|away)$|^(?:screen|स्क्रीन) (?:saaf|साफ़|साफ) (?:karo|kar do|करो|कर दो|कर)$|"
                    r"^(?:स्क्रीन|स्क्रीन वरचं) साफ कर$")


def basics(t: str, lang: str = "en") -> Instant | None:
    """Brightness, Do Not Disturb, screenshots, finding a file, and volume in Hindi, Marathi and Hinglish (#5).
    The command speaks its own result, in your reply language."""
    from .languages import phrase

    if m := _BRIGHT_SET.match(t):
        level = min(100, int(m.group(1)))
        return Instant(phrase("brightness_set", lang, n=level), [f"brightness {level}"])
    if m := _BRIGHT_STEP.match(t):
        word = m.group(1) or ("up" if "bright" in (m.group(2) or "") else "down")
        return Instant("", [f"brightness {word}"])
    if m := _BRIGHT_SAY.match(t):
        return Instant("", [f"brightness {'up' if m.group('up') else 'down'}"])
    if m := _VOL_SAY.match(t):
        return Instant("", [f"volume {'up' if m.group('up') else 'down'}"])
    if _MUTE_SAY.match(t):
        return Instant("", ["volume mute"])
    if m := _DND.match(t):
        word = next(g for g in m.group("a", "b", "c", "d", "e") if g)
        state = "off" if word in {"off", "disable", "stop", "end", "band", "बंद", "ऑफ"} else "on"
        return Instant("", [f"focus {state}"])
    if _CLEAR_LAST.match(t):  # only his newest drawing (Q15)
        return Instant("", ["clear last"])
    if _CLEAR.match(t):  # his drawings (Q15)
        return Instant("", ["clear"])
    if m := _SWITCH.match(t):
        thing = next(v for k, v in m.groupdict().items() if k.startswith("thing") and v)
        word = next(g for g in m.group("a", "b", "c", "d") if g)
        state = "off" if word in {"off", "disable", "band", "बंद", "ऑफ"} else "on"
        kind = "dark mode" if re.search(r"dark|डार्क", thing) else "wifi"
        return Instant("", [f"toggle {kind} {state}"])
    if m := _SHOT.match(t):
        what = (m.group("what") or m.group("what2") or m.group("what3") or "screen").strip()
        kind = "window" if "window" in what else "selection" if re.search(r"part|area|region|selection|bit", what) \
            else "screen" if re.fullmatch(r"(?:whole |entire |full )?screen|desktop", what) else ""
        if kind:
            return Instant(phrase("shot_pick", lang) if kind == "selection" else "", [f"screenshot {kind}"])
    if m := _FIND.match(t):
        query = (m.group("q") or m.group("q2") or m.group("q3") or "").strip()
        kind = m.group("kind") or ""
        query += " pdf" if kind == "pdf" and "pdf" not in query else ""
        if query and len(query) <= 60 and not re.search(r"\b(and|then|aur)\b", query):
            return Instant("", [f"findfile {query}"])
    return None


_POLITE = re.compile(r"^(?:please |can you |could you |would you |will you |kindly )+|(?: please| for me| now)+$")


# "Undo that" and "what did you do today?" (the journal answers them: see journal.py), in English, Hinglish,
# Hindi and Marathi. Only the short forms: "undo the changes in my document" is a task for the screen.
_UNDO = re.compile(
    r"^(?:undo|undo (?:that|it|this|the last (?:thing|one|step)|what you (?:just )?did)"
    r"|(?:take|put) (?:that|it) back|reverse (?:that|it)|revert (?:that|it))$"
    r"|^(?:(?:woh?|vo|ye|yeh|isko|usko|wo) )?(?:undo|wapas|vapas|pehle jaisa|pahle jaisa) (?:karo|kar do|kardo|kariye|le lo|lelo)$"
    r"|^(?:(?:वो|वह|यह|ये|इसे|उसे) )?(?:अनडू|वापस|पहले जैसा) (?:करो|कर दो|कीजिए|करिए|ले लो)$"
    r"|^(?:(?:ते|हे) )?(?:अनडू|परत|आधीसारखं|पूर्वीसारखं) (?:कर|करा|घे|घ्या)$")
_WHAT_DONE = re.compile(
    r"^(?:what (?:did you (?:just )?do|have you (?:been )?(?:done|doing))(?: today| so far| just now)?"
    r"|show me what you (?:did|have done)(?: today)?)$"
    r"|^(?:(?:aaj|tumne|aapne|tune) )*(?:kya|kya kya) kiya(?: (?:aaj|abhi|hai))*$"
    r"|^(?:(?:आज|तुमने|आपने|तूने) )*(?:क्या|क्या क्या) किया(?: (?:आज|अभी|है))*$"
    r"|^(?:(?:आज|तू|तुम्ही) )*(?:काय|काय काय) (?:केलं|केलंस|केले|केलेत|केलंत)(?: आज)?$")


# "What did you do yesterday / last week / on Monday?": the journal's tasks (#12)
_PAST_DAY = (r"yesterday|this week|last week|this month|last month|(?:last )?(?:monday|tuesday|wednesday|thursday|friday|"
             r"saturday|sunday)|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}")
_PAST = re.compile(
    rf"^(?:what (?:did you do|have you done)|show me what you did)(?: for me)? (?:on )?(?P<a>{_PAST_DAY})$"
    r"|^(?:(?:tumne|aapne|tune) )?(?P<b>kal) (?:(?:tumne|aapne|tune) )?(?:kya|kya kya) kiya(?: tha)?$"
    r"|^(?:(?:तुमने|आपने|तूने) )?(?P<c>कल) (?:(?:तुमने|आपने|तूने) )?(?:क्या|क्या क्या) किया(?: था)?$"
    r"|^(?:(?:तू|तुम्ही) )?(?P<d>काल) (?:(?:तू|तुम्ही) )?(?:काय|काय काय) (?:केलं|केलंस|केले|केलेत|केलंत)(?: होतं)?$")


# "Show me your activity": the Activity window (activity.py). Not "open Activity Monitor", which is an app.
_ACTIVITY = re.compile(
    r"^(?:show|open|see)(?: me)?(?: (?:the|your))? activity(?: (?:view|window|list))?$"
    r"|^(?:(?:apni|apna|teri) )?activity (?:dikhao|dikha|dikhado|dikha do|kholo|khol|dakhav|dakhva|ughad|ughada)$"
    r"|^(?:(?:अपनी|तुझी|तुमची) )?(?:एक्टिविटी|ऐक्टिविटी|ॲक्टिव्हिटी|अॅक्टिव्हिटी|activity) "
    r"(?:दिखाओ|दिखा दो|दिखाइए|खोलो|दाखव|दाखवा|उघड|उघडा)$")


def asks_play(text: str, wake_word: str = "rohit") -> bool:
    """ "Open Safari and YouTube, play a song from Aashiqui 2": a video to start, not work on screen."""
    return wants_video(_normalize(text, wake_word)) is not None


def asks_activity(text: str, wake_word: str = "rohit") -> bool:
    return bool(_ACTIVITY.match(_normalize(text, wake_word)))


_NEVER = re.compile(
    r"^(?:what (?:will|would|do) you never do|what (?:won't|will you not|wouldn't|would you not) you do"
    r"|what won't you do|what are your (?:rules|limits)|what do you refuse to do|what (?:will|do) you refuse to do)$"
    r"|^(?:(?:tum|aap|tu) )?(?:kabhi )?kya nahi (?:karoge|karenge|karega|karte|karta)(?: kabhi)?$"
    r"|^(?:(?:तुम|आप|तू) )?(?:कभी )?क्या नहीं (?:करोगे|करेंगे|करेगा|करते|करता)(?: कभी)?$"
    r"|^(?:(?:तू|तुम्ही) )?(?:कधीच )?काय (?:करणार नाहीस|करणार नाही|करत नाहीस|करत नाही)(?: कधीच)?$")


def asks_never(text: str, wake_word: str = "rohit") -> bool:
    """ "What will you never do?": his never-do list (#2)."""
    return bool(_NEVER.match(_normalize(text, wake_word)))


def asks_undo(text: str, wake_word: str = "rohit") -> bool:
    return bool(_UNDO.match(_normalize(text, wake_word)))


_AGAIN = re.compile(
    r"^(?:(?:do|try) (?:it|that|this) (?:again|once more|one more time)|again|same again|repeat (?:that|it)"
    r"|one more time|once more|do the same(?: thing)? again)$"
    r"|^(?:(?:woh?|vo|ye|yeh) )?(?:phir se|fir se|phirse|firse|dobara|dubara)(?: (?:karo|kar do|kardo|kariye))?$"
    r"|^(?:(?:वो|वह|यह|ये) )?(?:फिर से|फिरसे|दोबारा)(?: (?:करो|कर दो|कीजिए|करिए))?$"
    r"|^(?:(?:ते|हे) )?(?:पुन्हा|परत एकदा)(?: (?:कर|करा))?$")


def asks_again(text: str, wake_word: str = "rohit") -> bool:
    """ "Do it again", "phir se karo", "फिर से करो", "पुन्हा कर": the last request, once more (#12)."""
    return bool(_AGAIN.match(_normalize(text, wake_word)))


_READ_HI = "(?:\u092a\u0922\u093c|\u092a\u095d|\u092a\u0922)"  # पढ़, however its dot is typed
_REST = re.compile(
    r"^(?:please )?(?:read|say|tell)(?: me)?(?: out)? the rest(?: of (?:it|that))?"
    r"(?: out(?: loud)?| aloud)?(?: please)?$"
    r"|^(?:what's|what is) the rest$"
    r"|^(?:baaki|baki)(?: ka)?(?: bhi)? (?:padho|padh do|sunao|suna do|batao|bata do)$"
    rf"|^(?:बाकी|बाक़ी)(?: का)?(?: भी)? (?:{_READ_HI}ो|{_READ_HI} दो|सुनाओ|सुना दो|बताओ|बता दो)$"
    r"|^(?:बाकीचं|बाकीचे|उरलेलं|उरलेले)(?: पण)? (?:वाच|वाचा|सांग|सांगा|वाचून दाखव|वाचून दाखवा)$")
_ALOUD = re.compile(
    r"\b(?:aloud|out loud)\b|\bread\b.{0,40}\b(?:out|to me)\b"
    r"|\bpadh ?(?:kar|ke) (?:sunao|suna do|batao)\b"
    rf"|{_READ_HI} ?(?:कर|के) (?:सुनाओ|सुना दो|बताओ)|वाचून (?:दाखव|सांग)|मोठ्याने वाच")


def asks_rest(text: str, wake_word: str = "rohit") -> bool:
    """ "Read the rest", "baaki sunao", "बाकी पढ़ो", "बाकीचं वाच": what he only showed of his last reply (#14)."""
    return bool(_REST.match(_normalize(text, wake_word)))


def asks_aloud(text: str) -> bool:
    """ "Read it out", "padhkar sunao", "वाचून दाखव": you want all of this reply spoken (#14)."""
    return bool(_ALOUD.search(text.lower()))


def asks_what_done(text: str, wake_word: str = "rohit") -> bool:
    return bool(_WHAT_DONE.match(_normalize(text, wake_word)))


def asks_past(text: str, wake_word: str = "rohit") -> str:
    """ "What did you do last week?" -> "last week"; "" when it's not about an earlier day."""
    m = _PAST.match(_normalize(text, wake_word))
    return next((g for g in m.groups() if g), "") if m else ""


def _normalize(text: str, wake_word: str) -> str:
    t = text.lower().strip()
    t = t.replace("’", "'")
    t = re.sub(rf"^(?:(?:hey|ok|okay|hi|yo)\s+)?{re.escape(wake_word.lower())}\b[\s,.!?]*", "", t)
    t = re.sub(rf"[\s,]*\b{re.escape(wake_word.lower())}$", "", t)
    t = t.strip(" .!?,\u0964")  # and the Devanagari full stop
    for _ in range(2):
        t = _POLITE.sub("", t).strip(" .!?,\u0964")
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


def match(text: str, title: str = "Boss", wake_word: str = "rohit", now: float | None = None,
          lang: str = "en") -> Instant | None:
    t = _normalize(text, wake_word)
    if (quick := basics(t, lang)) is not None:
        return quick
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
    if (play := wants_video(t)) is not None:
        what, browser = play
        return Instant("", [f"play {what}" + (f" | {browser}" if browser else "")])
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
