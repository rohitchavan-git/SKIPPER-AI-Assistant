"""Terminal output: what you said, what he says, what he does."""

from __future__ import annotations

import os
import sys
import threading

_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None and os.environ.get("TERM") != "dumb"
_lock = threading.Lock()


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def cyan(t: str) -> str:
    return _c("36", t)


def green(t: str) -> str:
    return _c("32", t)


def red(t: str) -> str:
    return _c("31", t)


def yellow(t: str) -> str:
    return _c("33", t)


def dim(t: str) -> str:
    return _c("2", t)


def bold(t: str) -> str:
    return _c("1", t)


class Console:
    """Prints one reply as a single line that grows sentence by sentence."""

    def __init__(self, name: str = "Skipper", stream=None) -> None:
        self.name = name
        self.stream = stream or sys.stdout
        self._open = False

    def _write(self, text: str) -> None:
        with _lock:
            self.stream.write(text)
            self.stream.flush()

    def you(self, text: str) -> None:
        self.end()
        self._write(f"{bold('You')} {dim('›')} {text}\n")

    def her(self, sentence: str) -> None:
        if not self._open:
            self._write(f"{cyan(bold(self.name))} {dim('›')} {sentence}")
            self._open = True
        else:
            self._write(f" {sentence}")

    def act(self, text: str) -> None:
        self.end()
        self._write(dim(f"  {text}" if text.startswith("\u2713") else f"  ⚙ {text}") + "\n")

    def info(self, text: str) -> None:
        self.end()
        self._write(dim(text) + "\n")

    def warn(self, text: str) -> None:
        self.end()
        self._write(yellow(text) + "\n")

    def error(self, text: str) -> None:
        self.end()
        self._write(red(text) + "\n")

    def end(self) -> None:
        if self._open:
            self._write("\n")
            self._open = False
