"""RpcRouter: one owner of the `rpc` frame type, so several features can each add a method.

Part of sync/protocol. A frame type can be registered only once, so the engine registers the
router for `rpc` and features add `method -> handler` here (SyncEngine.register_rpc). Each method
has its own lowest mode; the router reuses the policy's `refusal`, so a method is members-only
content like any other frame. Handlers run on the inbox thread under the room's lock: they read
local stores and never send.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.sync.protocol.policy import MEMBERS_ONLY, Registration, Sender, refusal
from signal_rooms.wire import Request

# args (already checked as an object) and the sender in; the result object out. ValueError = an
# error reply in words.
RpcHandler = Callable[[dict[str, Any], Sender], dict[str, Any]]


class RpcRouter:
    """Routes an `rpc` request to the handler added for its method."""

    def __init__(self) -> None:
        self._methods: dict[str, tuple[RpcHandler, str | None]] = {}

    def add(self, method: str, handler: RpcHandler, min_mode: str | None = None) -> None:
        """Answer `method`; both sides need at least `min_mode` (None: any member).

        Raises:
            ValueError: `method` is already added.
        """
        if method in self._methods:
            raise ValueError(f"rpc method {method} is already registered")
        self._methods[method] = (handler, min_mode)

    def handle(self, request: Request, sender: Sender) -> dict[str, Any]:
        """The `rpc` frame handler: `{"result": ...}`.

        Raises:
            ValueError: unknown method, a refusal by the policy (in words), or the handler's own.
        """
        # A direct message answers no method at all, whatever a later unit registers.
        dm = sender.room is not None and sender.room.dm
        entry = None if dm else self._methods.get(request.body["method"])
        if entry is None:
            raise ValueError("unknown method")
        handler, min_mode = entry
        words = refusal(Registration(lambda r, s: {}, MEMBERS_ONLY, True, min_mode), sender)
        if words is not None:
            raise ValueError(words)
        return {"result": handler(request.body["args"], sender)}
