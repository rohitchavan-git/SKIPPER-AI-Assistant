"""One thread for the speech model.

MLX, which runs Whisper on the Mac's graphics chip, ties a model to the thread that loaded it: read with it
from another thread and it fails with "There is no Stream(gpu, 1) in current thread". SKIPPER loads the model
in the background and hears you on other threads, so all of the model's work is handed to this one."""

from __future__ import annotations

import queue
import threading
from concurrent.futures import Future
from typing import Any, Callable


class OneThread:
    """Runs what it is given on one thread of its own, in order. The thread starts with the first job and
    never keeps the app from quitting."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self._starting = threading.Lock()

    def run(self, job: Callable[..., Any], *args: Any) -> Any:
        """The job's answer, or its error, as if it had been called here."""
        if threading.current_thread() is self._thread:
            return job(*args)  # already there: waiting for itself would never end
        with self._starting:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, name=self.name, daemon=True)
                self._thread.start()
        done: Future = Future()
        self._jobs.put((done, job, args))
        return done.result()

    def _work(self) -> None:
        while True:
            self._one(*self._jobs.get())

    @staticmethod
    def _one(done: Future, job: Callable[..., Any], args: tuple) -> None:
        try:
            answer = job(*args)
        except BaseException as e:  # the one who asked hears of it; this thread goes on
            done.set_exception(e)
        else:
            done.set_result(answer)
