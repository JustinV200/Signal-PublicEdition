"""InboxLoop: the one loop that reads the sidecar's inbox and answers every request.

Part of sync/. Pair items (strangers who reached a rendezvous endpoint) go to the pairing host;
everything else goes to the sync engine. The loop never dies on a peer's input and never sends
anything itself, so it can't block on a peer.
"""

import logging
import threading
from collections.abc import Callable
from typing import Any

from signal_rooms.sidecar import MsgLink, SidecarError
from signal_rooms.sync.engine import SyncEngine
from signal_rooms.wire import encode_error

logger = logging.getLogger(__name__)

INBOX_WAIT_MS = 2000
RETRY_S = 1.0


class InboxLoop:
    """Reads `link.inbox_next` and replies, until stopped."""

    def __init__(
        self,
        link: Callable[[], MsgLink | None],
        engine: SyncEngine,
        pairing: Callable[[], Any | None],
        wait_ms: int = INBOX_WAIT_MS,
    ) -> None:
        self._wait_ms = wait_ms
        self._link = link
        self._engine = engine
        self._pairing = pairing

    def run(self, stop: threading.Event) -> None:
        """Serve the inbox until `stop` is set."""
        while not stop.is_set():
            link = self._link()
            if link is None:
                stop.wait(RETRY_S)
                continue
            try:
                item = link.inbox_next(self._wait_ms)
            except SidecarError as error:
                logger.debug("sync: inbox read failed: %s", error)
                stop.wait(RETRY_S)
                continue
            if item is not None:
                self._answer(link, item)

    def _answer(self, link: MsgLink, item: dict) -> None:
        """Reply to one item; any failure of ours is an error reply, never a crash."""
        try:
            reply = self._dispatch(item)
        except Exception:  # a peer's input must never kill the loop
            logger.exception("sync: handling an inbox item failed")
            reply = encode_error("failed")
        try:
            link.inbox_reply(item["id"], reply)
        except SidecarError as error:  # the id expired, or the sidecar went away
            logger.debug("sync: reply not delivered: %s", error)

    def _dispatch(self, item: dict) -> bytes:
        if item["via"] != "pair":
            return self._engine.handle_msg(item)
        host = self._pairing()
        if host is None:
            return encode_error("pairing isn't running")
        return host.handle(item)
