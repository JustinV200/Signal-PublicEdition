"""Log heads our waiting items name but we don't hold: the puller asks for them.

Part of sync/rooms. An item carries the log head its author had. If that entry was later dropped
(a concurrent kick, say) it may only be a fork tip among many, so the puller asks for it by hash
too; the gate stores it because its author is anchored. Only items by current or cut-off
members count, so a stranger's items can't crowd the request with junk heads.
"""

from signal_rooms.content import PENDING, LogView, RoomItems
from signal_rooms.log import LogStore


def unsynced_item_heads(
    items: RoomItems, view: LogView, log: LogStore, author: str | None = None
) -> frozenset[str]:
    """Heads of held waiting items by members or cut-off keys that `log` lacks (caller locks).

    With `author`, only that key's items.
    """
    heads = set()
    for record in items.store.index.items():
        verdict = items.verdict(record.hash)
        if author not in (None, record.author):
            continue
        if verdict is None or verdict.status != PENDING or not _counts(view, record.author):
            continue
        if log.get(record.body["head"]) is None:
            heads.add(record.body["head"])
    return frozenset(heads)


def _counts(view: LogView, author: str) -> bool:
    """Whether `author` is a member now or was cut off (kicked, left, rotated out)."""
    return view.has_member(author) or (
        view.room_id is not None and author in view.current().cutoffs
    )
