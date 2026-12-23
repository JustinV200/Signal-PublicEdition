"""Match the owner's own [gates] patterns in a long-lived worker process, with a time limit.

One worker (gates/pattern_worker.py) holds the compiled patterns. Each check sends the
texts and waits up to CUSTOM_MATCH_TIMEOUT_S for the reply: only the read is timed. The
write can't block, because the worker sits idle between strict one-at-a-time requests,
and any failure kills it. On a timeout, a dead worker or a bad reply the worker is killed
(by its own handle) and restarted on the next check, and the check returns COULDNT_CHECK
so the owner is asked (fail toward asking). Logged once.
"""

import json
import logging
import queue
import subprocess
import sys
import threading
import weakref
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

# The budget for reading one check's reply, once the worker is up.
CUSTOM_MATCH_TIMEOUT_S = 0.05
# A fresh worker needs a moment to start Python and compile; only the first check waits.
WORKER_START_TIMEOUT_S = 10.0


class CouldntCheck:
    """The result type of a check that timed out or failed: ask, naming no pattern."""


# What find_match returns when it couldn't check (compare with `is`).
COULDNT_CHECK = CouldntCheck()
WORKER_SCRIPT = Path(__file__).with_name("pattern_worker.py")


class _Worker:
    """One running child plus a thread that turns its output lines into a queue."""

    def __init__(self, patterns: Sequence[str]) -> None:
        self.process = subprocess.Popen(  # noqa: S603 - our own interpreter and script
            [sys.executable, "-I", "-S", str(WORKER_SCRIPT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        self.replies: queue.Queue[str] = queue.Queue()
        threading.Thread(target=self._pump, daemon=True).start()
        self.is_ready = False
        self._send({"patterns": list(patterns)})

    def _pump(self) -> None:
        for line in self.process.stdout:  # type: ignore[union-attr]
            self.replies.put(line)
        self.replies.put("")  # end of output: the worker died

    def _send(self, message: dict) -> None:
        self.process.stdin.write(json.dumps(message) + "\n")  # type: ignore[union-attr]
        self.process.stdin.flush()  # type: ignore[union-attr]

    def _reply(self, timeout_s: float) -> dict:
        """The next reply object; raises queue.Empty on timeout, ValueError when dead."""
        line = self.replies.get(timeout=timeout_s)
        if not line:
            raise ValueError("worker exited")
        return json.loads(line)

    def check(self, texts: Sequence[str]) -> int | None:
        """The index of the first matching pattern, or None."""
        if not self.is_ready:
            self._reply(WORKER_START_TIMEOUT_S)
            self.is_ready = True
        self._send({"texts": list(texts)})
        return self._reply(CUSTOM_MATCH_TIMEOUT_S)["index"]

    def kill(self) -> None:
        """Stop the child and reap it."""
        self.process.kill()
        self.process.wait()
        for stream in (self.process.stdin, self.process.stdout):
            if stream:
                stream.close()


def _kill_worker(worker: _Worker) -> None:
    worker.kill()


class CustomPatterns:
    """The owner's patterns, matched in a worker. Safe to leave unclosed (it dies with us)."""

    def __init__(self, patterns: Sequence[str]) -> None:
        """Start the worker now (off the first check's path) unless there are no patterns."""
        self._patterns = tuple(patterns)
        self._worker: _Worker | None = None
        self._has_warned = False
        self._finalizer: weakref.finalize | None = None
        if self._patterns:
            try:
                self._start()
            except Exception:  # noqa: BLE001 - the first check retries, or asks
                self._has_warned = True
                logger.warning("starting the custom [gates] pattern worker failed", exc_info=True)

    def _start(self) -> _Worker:
        self._worker = _Worker(self._patterns)
        if self._finalizer:
            self._finalizer.detach()
        self._finalizer = weakref.finalize(self, _kill_worker, self._worker)
        return self._worker

    def find_match(self, texts: Sequence[str]) -> str | CouldntCheck | None:
        """The first pattern matching any of `texts` (the pattern text), or None.

        Returns COULDNT_CHECK on a timeout, a dead worker or any bad reply, so the
        caller asks the owner without naming a pattern.
        """
        if not self._patterns:
            return None
        worker = None
        try:
            worker = self._worker or self._start()
            index = worker.check(texts)
            if index is not None and not (
                isinstance(index, int) and 0 <= index < len(self._patterns)
            ):
                raise ValueError("bad reply")
        except Exception:  # noqa: BLE001 - every failure asks; the cause is only logged
            self._fail(worker)
            return COULDNT_CHECK
        return None if index is None else self._patterns[index]

    def _fail(self, worker: _Worker | None) -> None:
        if worker:
            worker.kill()
        self._worker = None  # the next check starts a fresh one
        if not self._has_warned:
            self._has_warned = True
            logger.warning(
                "checking a custom [gates] pattern failed or timed out; asking", exc_info=True
            )

    def close(self) -> None:
        """Kill the worker now (tests; the process also ends with ours)."""
        if self._worker:
            self._worker.kill()
            self._worker = None
