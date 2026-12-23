"""Posting our own items and the cut-off a kick records, on top of RoomItems.

Part of content/. Split from room_items.py: this is the author's side (what to sign next, what
the kicker had), room_items.py is the receiver's side (verdicts).
"""

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.content.item import ItemError, ItemHeader, item_bundle, sign_item
from signal_rooms.content.judge import ACCEPT
from signal_rooms.content.log_view import LogView
from signal_rooms.content.store import ContentStoreError
from signal_rooms.signing import SignedRecord

if TYPE_CHECKING:
    from signal_rooms.content.room_items import RoomItems


def post_item(
    items: "RoomItems",
    key: Ed25519PrivateKey,
    view: LogView,
    what: tuple[str, Mapping[str, Any]],
    where: tuple[str, int],
) -> SignedRecord:
    """Sign, store and judge a new item of our own.

    Args:
        what: (item type, type fields).
        where: (endpoint node id of this device, unix ts).

    Raises:
        ItemError: the item can't be built, or the room wouldn't accept it.
    """
    item_type, fields = what
    if view.head is None or view.room_id is None:
        raise ItemError("the room has no log head yet")
    author = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    aseq, aprev = _next_link(items, view, author)
    header = ItemHeader(view.room_id, view.head, aseq, aprev, where[1], where[0])
    record = sign_item(key, header, item_type, fields)
    try:
        verdict = items.receive(item_bundle(record, fields), view).verdict
    except ContentStoreError as error:
        raise ItemError(str(error)) from error
    if verdict.status != ACCEPT:
        raise ItemError(f"the room wouldn't accept it: {verdict.reason}")
    return record


def _next_link(items: "RoomItems", view: LogView, author: str) -> tuple[int, str | None]:
    """(aseq, aprev) for the author's next item: chained in this admission, else a restart."""
    current = view.current()
    last = items.store.index.last_of(author)
    live = current.admitted.get(author)
    if last is not None and view.epoch(last.body["head"], author) == live:
        return last.body["aseq"] + 1, last.hash
    # A new admission restarts the chain but numbering continues above everything before it.
    cutoff = current.cutoffs.get(author)
    floor = max(last.body["aseq"] if last else 0, (cutoff.last_aseq or 0) if cutoff else 0)
    return floor + 1, None


def cutoff_for(items: "RoomItems", view: LogView, author: str) -> tuple[int | None, str | None]:
    """(last_aseq, last_item): the author's last accepted item of this admission, for the kick,
    leave and rotate entries ("what the kicker had"); (None, None) when there is none."""
    epoch = view.current().admitted.get(author)
    mine = [
        r
        for r in items.accepted_records()
        if r.author == author and view.epoch(r.body["head"], author) == epoch
    ]
    if not mine:
        return None, None
    last = max(mine, key=lambda r: r.body["aseq"])
    return last.body["aseq"], last.hash
