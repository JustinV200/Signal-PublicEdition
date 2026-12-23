"""OwnerDispatcher: answers the persistent owner inbox without blocking the daemon.

Each daemon round it:
- posts finished work through OwnerReplier, then removes that command: a fast
  command's reply (rcs_tool.fast), or a main call's (nothing once a text has
  reached main, since main answers it by its own rcs_notify; "Stopped." /
  "Fresh start." for `stop` / `new`; a fixed reply when main can't be reached;
  FAILURE_REPLY for anything else that failed);
- starts the next fast command on its own worker thread, and the next main
  call (MainLink) when none of that kind is running. `stop` and `new` (or
  their aliases) go to main in the inbox's order, so a `stop` right after a
  text interrupts the turn that text started. Either kind sets `answer_ready`
  when it finishes, so the daemon runs its next round at once instead of
  waiting out the poll interval.
Only commands the router accepted are in the inbox: the owner's own texts in their
verified owner channel. Any command whose matching or fast answer raises gets
FAILURE_REPLY and is removed, so no single text can stop the daemon or
crash-loop it. A command leaves the inbox only once answered, so a restart
answers it again. An answered command whose removal fails is remembered in
memory and skipped until a later round removes it, so it's never answered
twice. Commands older than the router's MAX_COMMAND_AGE are dropped unanswered.
Logs carry message ids and outcomes, never text.
"""

import concurrent.futures
import logging
import threading
from datetime import datetime
from typing import Protocol

from signal_jsonstate import StateFileError

from rcs_tool.fast import NEW, STOP, FastCommand, FastPath
from rcs_tool.owner import OwnerCommand, OwnerInbox, OwnerReplier

log = logging.getLogger(__name__)

# Fast commands that act on main instead of running a tool CLI.
MAIN_CONTROLS = frozenset({STOP, NEW})
FAILURE_REPLY = "Something went wrong on the PC, so I couldn't answer that. Try again."
# A running command and its answer (None: nothing to post).
_Running = tuple[OwnerCommand, concurrent.futures.Future[str | None]]
# A pending command and its fast command (None: it's a text for main).
_Classified = tuple[OwnerCommand, FastCommand | None]


class MainApi(Protocol):
    """What the dispatcher needs from main (main_link.MainLink, or a test fake).

    Each call returns at once with a Future of the reply to post (None: nothing).
    """

    def send(self, text: str) -> concurrent.futures.Future[str | None]:
        """Send one of the owner's texts to main."""
        ...

    def interrupt(self) -> concurrent.futures.Future[str | None]:
        """Stop main's running turn."""
        ...

    def clear(self) -> concurrent.futures.Future[str | None]:
        """Clear main."""
        ...


class OwnerDispatcher:
    """Runs owner commands through the fast path or main and posts the answers.

    Attributes:
        answer_ready: Set (from a worker thread) when a running command finishes.
    """

    def __init__(
        self, inbox: OwnerInbox, main: MainApi, replier: OwnerReplier, fast: FastPath
    ) -> None:
        """Args: the persistent inbox, main, the one way to post to the channel,
        and the fast-path table."""
        self._inbox = inbox
        self._main = main
        self._replier = replier
        self._fast = fast
        # One worker: fast commands run in order, off the daemon's thread.
        self._fast_pool = concurrent.futures.ThreadPoolExecutor(1, "rcs-fast")
        self._running: _Running | None = None
        self._fast_running: _Running | None = None
        self.answer_ready = threading.Event()
        # Answered ids whose removal from the inbox hasn't succeeded yet.
        self._answered: set[str] = set()

    def close(self) -> None:
        """Stop the fast worker without waiting: a stuck CLI dies at its 15 s timeout."""
        self._fast_pool.shutdown(wait=False, cancel_futures=True)

    def run(self, now: datetime) -> bool:
        """One round. Returns True if anything was posted.

        Raises:
            StateFileError: The inbox can't be used (the round is retried next time).
        """
        for message_id in list(self._answered):
            self._remove(message_id)
        for message_id in self._inbox.drop_expired(now):
            log.info("owner command %s expired unanswered", message_id)
        # Finish first, so the commands just answered aren't classified again below.
        posted = False
        if (fast := self._fast_running) and fast[1].done():
            self._fast_running = None
            posted |= self._post_answer(fast, "fast path", now)
        if (main := self._running) and main[1].done():
            self._running = None
            posted |= self._post_answer(main, "main", now)
        failed, classified = self._classify(now)
        self._start_fast(classified)
        self._start_main(classified)
        return posted or failed

    def _classify(self, now: datetime) -> tuple[bool, list[_Classified]]:
        """Each pending command with its fast command (None: a text for main).

        A command whose matching fails is answered with FAILURE_REPLY and removed,
        so no single text can stop the daemon or crash-loop it from the inbox.
        """
        posted, classified = False, []
        for command in self._pending():
            try:
                classified.append((command, self._fast.match(command.text)))
            except Exception as error:  # a fast-path bug: answer it rather than crash
                log.warning(
                    "owner command %s unmatched: %s", command.message_id, type(error).__name__
                )
                posted |= self._reply(FAILURE_REPLY, now)
                self._mark_answered(command.message_id)
        return posted, classified

    def _post_answer(self, running: _Running, lane: str, now: datetime) -> bool:
        """Post a finished command's answer and remove it; True if anything was posted."""
        command, future = running
        try:
            answer = future.result()
        except Exception as error:  # a bug in the lane, whatever it was: tell the owner
            log.warning(
                "owner command %s failed in the %s: %s",
                command.message_id,
                lane,
                type(error).__name__,
            )
            answer = FAILURE_REPLY
        # Removed whatever happened, so a command that breaks a lane can't crash-loop.
        posted = answer is not None and self._reply(answer, now)
        log.info("owner command %s done by the %s (replied=%s)", command.message_id, lane, posted)
        self._mark_answered(command.message_id)
        return posted

    def _start_fast(self, classified: list[_Classified]) -> None:
        if self._fast_running is not None:
            return
        for command, fast in classified:
            if fast is None or fast.action in MAIN_CONTROLS:
                continue
            future = self._fast_pool.submit(self._fast.answer, fast)
            future.add_done_callback(lambda _: self.answer_ready.set())
            self._fast_running = (command, future)
            log.info("owner command %s: fast %s", command.message_id, fast.action)
            return

    def _start_main(self, classified: list[_Classified]) -> None:
        if self._running is not None:
            return
        # Fast commands other than the controls never reach main.
        for command, fast in classified:
            if fast is not None and fast.action not in MAIN_CONTROLS:
                continue
            if fast is None:
                future = self._main.send(command.text)
            elif fast.action == STOP:
                future = self._main.interrupt()
            else:
                future = self._main.clear()
            future.add_done_callback(lambda _: self.answer_ready.set())
            self._running = (command, future)
            log.info("owner command %s: to main (%s)", command.message_id, fast and fast.action)
            return

    def _pending(self) -> list[OwnerCommand]:
        """The inbox's commands, minus those answered but not yet removed."""
        return [c for c in self._inbox.pending() if c.message_id not in self._answered]

    def _mark_answered(self, message_id: str) -> None:
        """Remember the command as answered, then try to remove it from the inbox."""
        self._answered.add(message_id)
        self._remove(message_id)

    def _remove(self, message_id: str) -> None:
        """Remove an answered command; on failure keep it remembered and retry next round."""
        try:
            self._inbox.remove(message_id)
        except StateFileError as error:
            log.warning("owner command %s answered but not removed yet: %s", message_id, error)
            return
        self._answered.discard(message_id)

    def _reply(self, text: str, now: datetime) -> bool:
        """Post one answer; True if anything (maybe) went out."""
        try:
            return self._replier.reply(text, now).sent > 0
        except StateFileError as error:
            log.warning("owner reply failed: %s", error)
            return True  # a chunk may have gone out before the ledger failed
