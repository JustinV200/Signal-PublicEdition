"""The update service the server and the CLI share: check, apply, undo, the view and the prompt.

One job at a time: a lock in this process, plus the running pid in update.json
so the CLI and the server never update at once. The jobs block (git, uv, npm),
so the server runs them in a worker thread; `log` takes each progress line.
"""

import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_console.updates.apply import apply_update
from signal_console.updates.check import UPSTREAM_URL, run_check
from signal_console.updates.edition import is_public_edition
from signal_console.updates.gitops import Git, GitError
from signal_console.updates.poststeps import PostSteps, PostStepTools
from signal_console.updates.prompt import build_prompt
from signal_console.updates.state import AVAILABLE, ERROR, is_running, load_state, update_state
from signal_console.updates.undo import NOTHING_TO_UNDO, UndoRefused, undo_blocker, undo_update

Log = Callable[[str], None]
BUSY_WORDS = "An update is already running."

log = logging.getLogger(__name__)


class UpdateBusy(RuntimeError):
    """An update or undo is already running (a 409)."""


class UpdateService:
    """Checks, applies and undoes public-edition updates for one checkout."""

    def __init__(
        self,
        repo_root: Path,
        state_path: Path,
        post_tools: PostStepTools,
        upstream_url: str = UPSTREAM_URL,
        on_stream_end: Callable[[], None] | None = None,
    ) -> None:
        """
        Args:
            repo_root: The checkout to update.
            state_path: Its update.json.
            post_tools: What the post-steps run (fakes in tests).
            upstream_url: The public edition's URL; tests pass a local bare repo. Never
                from a request.
            on_stream_end: Run once an apply or undo reply has ended (the server's
                ConsoleRestarter.start_pending); None in the CLI and tests.
        """
        self._repo_root = repo_root
        self._state_path = state_path
        self._git = Git(repo_root)
        self._post_steps = PostSteps(repo_root, post_tools)
        self._upstream_url = upstream_url
        self._job = threading.Lock()
        self._on_stream_end = on_stream_end

    def is_available(self) -> bool:
        """True in a public-edition checkout (the edition gate)."""
        return is_public_edition(self._repo_root)

    def view(self) -> dict[str, Any]:
        """The /api/updates body: the saved check plus whether a run is going and undo works."""
        state = load_state(self._state_path)
        running = self._job.locked() or is_running(state)
        return {
            "available_in_edition": self.is_available(),
            **{key: state[key] for key in ("state", "behind", "ahead", "dirty", "conflicts")},
            **{key: state[key] for key in ("checked_at", "message", "last_result")},
            "running": running,
            "can_undo": not running and self._undo_blocker(state) is None,
        }

    def check(self) -> dict[str, Any]:
        """Run a check and return the new view (the current one while a job runs)."""
        if not self._job.acquire(blocking=False):
            return self.view()
        try:
            if not is_running(load_state(self._state_path)):
                self._record_check()
        finally:
            self._job.release()
        return self.view()

    def apply_refusal(self) -> str | None:
        """Why Update can't start now, or None (the route's 409)."""
        view = self.view()
        if view["running"]:
            return BUSY_WORDS
        return None if view["state"] == AVAILABLE else "There's no clean update to apply."

    def undo_refusal(self) -> str | None:
        """Why Undo can't start now, or None (the route's 409)."""
        if self.view()["running"]:
            return BUSY_WORDS
        return self._undo_blocker(load_state(self._state_path))

    def apply(self, log_line: Log) -> bool:
        """Re-check, then update when the check is still clean. True when it all worked.

        Raises:
            UpdateBusy: Another update or undo is running.
        """

        def job() -> bool:
            if self._record_check()["state"] != AVAILABLE:
                log_line(load_state(self._state_path)["message"])
                return False
            return apply_update(self._git, self._state_path, self._post_steps, log_line)

        return self._run_job(job, log_line)

    def undo(self, log_line: Log) -> bool:
        """Undo the last update. True when it and its post-steps worked.

        Raises:
            UpdateBusy: Another update or undo is running.
        """

        def job() -> bool:
            try:
                return undo_update(self._git, self._state_path, self._post_steps, log_line)
            except UndoRefused as refusal:
                log_line(str(refusal))
                return False

        return self._run_job(job, log_line)

    def stream_ended(self) -> None:
        """Called by the route after an apply or undo reply ended: starts an asked-for restart.

        Raises:
            OSError: The restart helper couldn't start.
        """
        if self._on_stream_end is not None:
            self._on_stream_end()

    def prompt(self) -> str:
        """The Hand to Claude merge prompt for the current state."""
        try:
            head: str | None = self._git.head()
        except GitError:
            head = None
        return build_prompt(load_state(self._state_path), head)

    def _record_check(self) -> dict[str, Any]:
        # An `error` result carries no counts, so the last good ones stay (spec 7.2).
        return update_state(self._state_path, **run_check(self._git, self._upstream_url))

    def _run_job(self, job: Callable[[], bool], log_line: Log) -> bool:
        """Run `job` holding both locks; a git failure is logged and saved as `error`."""
        if not self._job.acquire(blocking=False):
            raise UpdateBusy(BUSY_WORDS)
        try:
            # shortcut: read-then-write, so two processes starting in the same instant
            # could both pass; the page and the CLI are one person's clicks.
            if is_running(load_state(self._state_path)):
                raise UpdateBusy(BUSY_WORDS)
            update_state(self._state_path, running=os.getpid())
            try:
                return job()
            except GitError as error:
                log_line(str(error))
                update_state(
                    self._state_path, state=ERROR, message=str(error), last_result=str(error)
                )
                return False
            finally:
                update_state(self._state_path, running=None)
        finally:
            self._job.release()

    def _undo_blocker(self, state: dict[str, Any]) -> str | None:
        if not state.get("pre_update_sha"):
            return NOTHING_TO_UNDO
        try:
            return undo_blocker(self._git, state)
        except GitError:
            log.warning("couldn't tell whether the last update can be undone", exc_info=True)
            return "Couldn't read the checkout's git state."
