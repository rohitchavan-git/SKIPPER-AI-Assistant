"""Turn a streaming model reply into things to say and commands to run, as it arrives.

The model writes plain sentences, plus commands on their own lines:

    On it, Boss. Opening Safari.
    >> open_app Safari

`ReplyParser.feed(delta)` returns ("say", sentence) items the moment a
sentence is complete, so the voice starts after the first sentence instead
of after the whole reply, and ("act", "open_app Safari") items the moment a
command line is complete (the same idea as freefall's one-command-per-line
planner). A command written mid-line ("Opening it now. >> open_app Safari")
is accepted too. Command lines are never spoken.
"""

from __future__ import annotations

import re

Item = tuple[str, str]  # ("say", text) | ("act", command)

_TERM = re.compile(r"([.!?…।]+)([\"'”’)\]]*)(\s+)")
_ABBREV = {"mr", "mrs", "ms", "dr", "st", "sr", "jr", "vs", "etc", "e.g", "i.e", "approx", "prof", "inc", "ltd", "mt"}
SOFT_SPLIT_CHARS = 160  # a long sentence with no full stop yet is split at a comma past this length
_SOFT = re.compile(r"[,;:]\s|\s[–—-]\s")

_MD_LINK = re.compile(r"\[([^\]]+)\]\((?:[^)]+)\)")
_URL = re.compile(r"https?://\S+")
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.M)
_HEADING = re.compile(r"^\s*#{1,6}\s*", re.M)
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")
_HAS_WORD = re.compile(r"\w")


def clean_for_speech(text: str) -> str:
    """Strip what a voice should not read: markdown, links, emoji."""
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub("the link", text)
    text = _HEADING.sub("", text)
    text = _BULLET.sub("", text)
    text = text.replace("**", "").replace("__", "").replace("`", "").replace("*", "").replace(">", "")
    text = _EMOJI.sub("", text)
    text = " ".join(text.split())
    return text if _HAS_WORD.search(text) else ""


def _is_abbrev(text: str, dot_at: int) -> bool:
    words = text[:dot_at].split()
    if not words:
        return False
    word = words[-1].lstrip("(\"'").lower()
    return word in _ABBREV


def split_sentences(text: str) -> tuple[list[str], str]:
    """Complete sentences in `text`, and the unfinished rest."""
    out: list[str] = []
    start = 0
    for m in _TERM.finditer(text):
        if m.group(1) == "." and _is_abbrev(text, m.start(1)):
            continue
        sentence = text[start : m.end(2)].strip()
        if sentence:
            out.append(sentence)
        start = m.end()
    return out, text[start:]


class ReplyParser:
    def __init__(self) -> None:
        self.buf = ""
        self.line_start = True

    def feed(self, delta: str) -> list[Item]:
        self.buf += delta
        return self._drain(final=False)

    def flush(self) -> list[Item]:
        return self._drain(final=True)

    @staticmethod
    def _say(texts: list[str]) -> list[Item]:
        items = []
        for t in texts:
            spoken = clean_for_speech(t)
            if spoken:
                items.append(("say", spoken))
        return items

    def _say_all(self, text: str) -> list[Item]:
        sentences, rest = split_sentences(text)
        return self._say(sentences + [rest])

    def _drain(self, final: bool) -> list[Item]:
        items: list[Item] = []
        while self.buf:
            if self.line_start:
                head = self.buf.lstrip(" \t")
                # A command line, or what may still become one (">" or blanks so far).
                if head.startswith(">>") or (not final and ">>".startswith(head)):
                    nl = self.buf.find("\n")
                    if nl == -1 and not final:
                        break
                    line = (self.buf if nl == -1 else self.buf[:nl]).strip()
                    self.buf = "" if nl == -1 else self.buf[nl + 1 :]
                    if line.startswith(">>"):
                        command = line[2:].strip()
                        if command:
                            items.append(("act", command))
                    elif line:
                        items += self._say_all(line)
                    continue
            nl = self.buf.find("\n")
            marker = self.buf.find(">>")
            if marker != -1 and (nl == -1 or marker < nl):
                items += self._say_all(self.buf[:marker])
                self.buf = self.buf[marker:]
                self.line_start = True
                continue
            if nl != -1:
                items += self._say_all(self.buf[:nl])
                self.buf = self.buf[nl + 1 :]
                self.line_start = True
                continue
            sentences, rest = split_sentences(self.buf)
            if not sentences and len(rest) > SOFT_SPLIT_CHARS:
                cuts = [m.end() for m in _SOFT.finditer(rest) if m.end() > 40]
                if cuts:
                    sentences, rest = [rest[: cuts[-1]]], rest[cuts[-1] :]
            if final:
                sentences, rest = sentences + [rest], ""
            if sentences:
                items += self._say(sentences)
                self.line_start = False
            self.buf = rest
            break
        return items
