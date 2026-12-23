"""The presence, typing and receipt frames members send us.

Part of presence/frames. All three are members-only; who sent one comes from the link (`sender`),
never from the body. Handlers run on the inbox thread under the room's lock, so they only update
memory: no sending, no disk, no other room's lock.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.presence.receipts import Mark, ReceiptBook
from signal_rooms.presence.tracker import PresenceTracker
from signal_rooms.presence.typing_state import TypingState
from signal_rooms.sync import Registration, Sender, SyncEngine
from signal_rooms.wire import Request


def register_frames(
    engine: SyncEngine,
    tracker: PresenceTracker,
    typers: TypingState,
    book: ReceiptBook,
    on_heard: Callable[[str], None],
) -> None:
    """Answer the three frames (once per engine). `on_heard(node)`: the node is up."""

    def presence(request: Request, sender: Sender) -> dict[str, Any]:
        if request.body["online"]:
            on_heard(sender.node)
        else:
            tracker.said_goodbye(sender.node)
        return {}

    def typing(request: Request, sender: Sender) -> dict[str, Any]:
        on_heard(sender.node)
        typers.set(sender.room_id, sender.key, request.body["typing"])
        return {}

    def receipt(request: Request, sender: Sender) -> dict[str, Any]:
        on_heard(sender.node)
        book.heard(sender.room_id, sender.key, Mark(**request.body))
        return {}

    engine.register("presence", Registration(presence, content=False))  # names no room
    engine.register("typing", Registration(typing))
    engine.register("receipt", Registration(receipt))
