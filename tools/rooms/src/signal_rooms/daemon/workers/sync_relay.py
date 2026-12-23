"""The member relay worker: runs this PC's room relays and uses other members' ones.

Named to sort after `sync`, because workers are made in name order and this one needs the engine.
It publishes `member_relay` and answers the `relay_offer` rpc. Relays follow the logs on this
thread every half second; telling members runs on a helper thread, so a slow peer can never
delay a kick.
"""

import logging
import os
import threading
import time
from collections.abc import Callable

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.member_relay import Announcer, OfferBook, RelayHost

logger = logging.getLogger(__name__)

# Proofs on one PC: relays on 127.0.0.1, only honoured with test signing on.
LOOPBACK_ENV = "SIGNAL_ROOMS_RELAY_LOOPBACK"
HOST_TICK_S = 0.5
ANNOUNCE_TICK_S = 5.0
HELPER_JOIN_S = 10.0


class MemberRelayWorker:
    """Steps the relay host here and the announcer on a helper thread."""

    name = "sync_relay"

    def __init__(self, host: RelayHost, book: OfferBook, announcer: Announcer) -> None:
        self._host = host
        self._book = book
        self._announcer = announcer

    def run(self, stop: threading.Event) -> None:
        """Serve until `stop` is set."""
        local = threading.Event()
        announce = lambda: self._announcer.step(time.monotonic())  # noqa: E731
        helper = threading.Thread(
            target=_every,
            args=(local, ANNOUNCE_TICK_S, announce),
            name="relay-announce",
            daemon=True,
        )
        helper.start()
        try:
            _every(stop, HOST_TICK_S, self._tick)
        finally:
            local.set()
            helper.join(HELPER_JOIN_S)

    def _tick(self) -> None:
        self._host.step()
        self._book.save_if_dirty()


def _every(stop: threading.Event, seconds: float, step: Callable[[], None]) -> None:
    """Call `step` every `seconds` until `stop`; a failed step is logged and the loop goes on."""
    while not stop.wait(seconds):
        try:
            step()
        except Exception:  # one bad step must not end the relays for good
            logger.exception("member relay: step failed")


def make(context: DaemonContext) -> MemberRelayWorker | None:
    """Build the host and announcer and register the rpc (None without sync)."""
    engine = context.components.get("sync")
    if engine is None:
        return None
    loopback = bool(context.test_signing and os.environ.get(LOOPBACK_ENV) == "1")
    book = OfferBook(context.state_dir, loopback)
    host = RelayHost(engine, context.state_dir, book, loopback)
    engine.register_rpc("relay_offer", book.handle)
    context.add_component("member_relay", host)
    return MemberRelayWorker(host, book, Announcer(engine, host))
