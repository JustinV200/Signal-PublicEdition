"""MainLink: hands the owner's channel texts, `stop` and `new` to main, off the daemon's thread.

The rcs daemon polls every few seconds and must keep polling while a daemon
call waits (ensure_main can restart main), so every call runs on one worker
thread, in order, and returns a concurrent Future of the reply rcs posts
itself: None after a text reached main (main answers by its own rcs_notify),
"Stopped." / "Fresh start." for the controls, or UNREACHABLE_REPLY when the
sessions daemon can't be reached or refuses. A text and `new` ask ensure_main
for main's id first, as the console does for every chat send (plan D12);
`stop` reads it from the tree instead, so it never starts a stopped main.
"""

import concurrent.futures
import logging
from collections.abc import Callable
from typing import Any

from signal_jsonstate import StateFileError

from rcs_tool.main_link.client import DaemonClient, DaemonError
from rcs_tool.main_link.framing import compose_text_message

log = logging.getLogger(__name__)

STOPPED_REPLY = "Stopped."
CLEARED_REPLY = "Fresh start."
UNREACHABLE_REPLY = (
    "Main isn't reachable on the PC right now, so it didn't get that. Try again in a bit."
)

Reply = concurrent.futures.Future[str | None]
MintJob = Callable[[], str]
"""Stores and returns a new reply job id (owner.mint_job with its state bound); may raise."""


class MainLink:
    """Thread-safe handle on main for the dispatcher: send, interrupt, clear, close."""

    def __init__(self, client: DaemonClient, mint_job: MintJob) -> None:
        """Args: client: talks to the sessions daemon (aimed at a fake one in tests);
        mint_job: makes the job id main replies with."""
        self._client = client
        self._mint_job = mint_job
        # One worker: calls reach main in the order the owner texted them.
        self._pool = concurrent.futures.ThreadPoolExecutor(1, "rcs-main")

    def send(self, text: str) -> Reply:
        """Send one of the owner's texts to main, framed as their own (framing.py)."""
        return self._submit(self._send, text)

    def interrupt(self) -> Reply:
        """Stop main's running turn (`stop`); never starts a stopped main."""
        return self._submit(self._interrupt)

    def clear(self) -> Reply:
        """Clear main through a handoff (`new`), starting main if it isn't running."""
        return self._submit(self._clear)

    def close(self) -> None:
        """Stop the worker without waiting: a stuck call ends at its reply timeout."""
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _submit(self, work: Callable[..., str | None], *args: Any) -> Reply:
        return self._pool.submit(_unless_unreachable, work, *args)

    def _send(self, text: str) -> None:
        message = compose_text_message(text, self._new_job_id())
        result = self._client.call("send", {"id": self._main_id(), "prompt": message})
        log.info("text sent to main (queued=%s)", isinstance(result, dict) and result.get("queued"))

    def _interrupt(self) -> str:
        # The tree, not ensure_main: `stop` must not start a stopped main. Interrupting
        # a main that isn't running is a no-op in the daemon.
        tree = self._client.call("tree")
        main = tree.get("main") if isinstance(tree, dict) else None
        if main is not None:
            self._client.call("interrupt", {"id": _agent_id(main, "tree")})
        return STOPPED_REPLY

    def _clear(self) -> str:
        self._client.call("clear", {"id": self._main_id()})
        return CLEARED_REPLY

    def _main_id(self) -> str:
        """Main's id, starting or restarting main when it isn't running."""
        return _agent_id(self._client.call("ensure_main"), "ensure_main")

    def _new_job_id(self) -> str | None:
        """A fresh job id, or None (logged) when minting failed."""
        try:
            return self._mint_job()
        except StateFileError as error:
            # The text still goes; main's reply just gets ordinary notify limits.
            log.warning("text job id not minted: %s", error)
            return None


def _agent_id(node: object, op: str) -> str:
    """The `id` of an agent node the daemon returned.

    Raises:
        DaemonError: `node` has no string id (`op` names the call, for the log).
    """
    if not isinstance(node, dict) or not isinstance(node.get("id"), str):
        raise DaemonError(f"{op} gave no agent id")
    return node["id"]


def _unless_unreachable(work: Callable[..., str | None], *args: Any) -> str | None:
    """Run one daemon call; a DaemonError becomes UNREACHABLE_REPLY (reason logged)."""
    try:
        return work(*args)
    except DaemonError as error:
        log.warning("main not reached: %s", error)
        return UNREACHABLE_REPLY
