"""The join worker: moves pending joins along and retires dead join codes.

Every few seconds (once the `sync` and `pairing` components exist; workers start in name order,
so they are looked up at tick time): advance every pending room (joined, denied, look again),
close open codes the log has revoked or whose author can no longer invite, and sign a
`code_revoke` for our own codes that ran out, so passes made before expiry stop working too.
It also publishes the `invites` component (invite pass keys, memory only), answers the invite rpc
methods once sync is up, and forgets expired invite keys.
"""

import logging
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.membership.join import (
    InviteKeys,
    advance_all,
    close_dead_codes,
    join_deps,
    register_invite_rpc,
    revoke_expired_codes,
)

log = logging.getLogger(__name__)
TICK_EVERY_S = 5.0


class JoinWorker:
    """Runs one join pass on a timer."""

    name = "join"

    def __init__(self, context: DaemonContext, keys: InviteKeys) -> None:
        self._context = context
        self._keys = keys
        self._rpc_registered = False

    def tick(self) -> None:
        """One pass; does nothing until sync and pairing are up."""
        components = self._context.components
        if components.get("sync") is None or components.get("pairing") is None:
            return
        deps = join_deps(self._context)
        if not self._rpc_registered:  # once: the router refuses a method added twice
            engine = deps.engine
            register_invite_rpc(lambda: join_deps(self._context), self._keys, engine.register_rpc)
            self._rpc_registered = True
        self._keys.sweep(deps.clock())
        for step in (advance_all, close_dead_codes, revoke_expired_codes):
            try:
                step(deps)
            except Exception:  # one failing step must not stop the others or the worker
                log.exception("join: %s failed", step.__name__)

    def run(self, stop: threading.Event) -> None:
        """Tick until `stop` is set."""
        while not stop.wait(TICK_EVERY_S):
            self.tick()


def make(context: DaemonContext) -> JoinWorker:
    """Publish the `invites` component and build the worker."""
    keys = InviteKeys()
    context.add_component("invites", keys)
    return JoinWorker(context, keys)
