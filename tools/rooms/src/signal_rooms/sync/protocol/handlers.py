"""The four sync frames this unit answers: heads, notify, want_entries, want_items.

Part of sync/protocol. Handlers read local stores only and never send, so the inbox thread can't
block on a peer (two daemons can't deadlock). When a peer's tips show something we lack, the
handler only tells `on_behind` (which queues a pull on the ticker thread). Each handler runs
under the room's lock; the server has already refused senders and modes that may not ask.
"""

from collections.abc import Callable
from typing import Any

from signal_rooms.content import item_bundle
from signal_rooms.log.entries.links import links_of
from signal_rooms.signing import SignedRecord, record_hash
from signal_rooms.sync.drops import for_requester
from signal_rooms.sync.peers import PeerKind
from signal_rooms.sync.protocol.packing import MAX_ITEMS_PER_REPLY, REPLY_BUDGET_BYTES, pack
from signal_rooms.sync.protocol.policy import (
    MEMBERS_ONLY,
    SYNC_KINDS_LOG,
    Registration,
    Sender,
)
from signal_rooms.sync.rooms import OpenRoom, is_behind
from signal_rooms.wire import Request

OnBehind = Callable[[str, str], None]


def _content_view(room: OpenRoom, sender: Sender) -> bool:
    """Whether item heads are swapped with this sender (both sides are members of a live room)."""
    return sender.kind is PeerKind.MEMBER and room.content_open()


def _check_behind(request: Request, sender: Sender, on_behind: OnBehind) -> None:
    """Queue a pull from the sender if its tips show an entry or item we lack."""
    room = sender.room
    assert room is not None  # the policy refused room-less senders already
    items = request.body["items"] if _content_view(room, sender) else []
    if is_behind(room, request.body["log"], items):
        on_behind(room.room_id, sender.node)


def _heads(on_behind: OnBehind) -> Callable[[Request, Sender], dict[str, Any]]:
    def handle(request: Request, sender: Sender) -> dict[str, Any]:
        _check_behind(request, sender, on_behind)
        room = sender.room
        assert room is not None
        items = room.item_heads() if _content_view(room, sender) else []
        return {"log": room.tips(), "items": items}

    return handle


def _notify(on_behind: OnBehind) -> Callable[[Request, Sender], dict[str, Any]]:
    def handle(request: Request, sender: Sender) -> dict[str, Any]:
        _check_behind(request, sender, on_behind)
        return {}

    return handle


def _ancestors(room: OpenRoom, starts: list[str]) -> set[str]:
    """Every held entry reachable from `starts` through parents (the starts included)."""
    seen: set[str] = set()
    todo = list(starts)
    while todo:
        current = todo.pop()
        if current not in seen and (record := room.log.get(current)) is not None:
            seen.add(current)
            todo += links_of(record.body)
    return seen


def _want_entries(request: Request, sender: Sender) -> dict[str, Any]:
    """The wanted entries and their ancestors the asker lacks, each chain oldest first."""
    room = sender.room
    assert room is not None
    known = _ancestors(room, request.body["have"])
    taken: set[str] = set()
    ordered: list[SignedRecord] = []
    for wanted in request.body["hashes"]:
        todo = [(wanted, False)]
        while todo:  # what an entry links to goes before it, so a cut reply holds no orphan
            current, is_ready = todo.pop()
            record = room.log.get(current)
            if is_ready:
                ordered.append(record)
            elif record is not None and current not in known and current not in taken:
                taken.add(current)
                todo += [(current, True), *((link, False) for link in links_of(record.body))]
    # Lazy, so only the records that fit the reply are turned into JSON.
    as_json = (record.to_json() for record in ordered)
    return {"entries": pack(as_json, MAX_ITEMS_PER_REPLY, REPLY_BUDGET_BYTES)}


def _want_items(request: Request, sender: Sender) -> dict[str, Any]:
    """Items after each author's aseq and by hash; what the asker's mode can't hold is stubbed."""
    room = sender.room
    assert room is not None
    store, limit = room.items.store, request.body["limit"]
    mode = room.mode_of(sender.key)
    cap = min(limit, MAX_ITEMS_PER_REPLY)
    picked: dict[str, dict[str, Any]] = {}  # by item hash, so a repeated row sends nothing twice
    for row in request.body["after"]:
        for bundle in store.after(row["author"], row["aseq"], cap - len(picked)):
            picked.setdefault(record_hash(bundle["record"]), bundle)
        if len(picked) >= cap:
            break
    for item_hash in request.body["hashes"]:
        record = store.get(item_hash)
        if record is not None and len(picked) < cap:
            picked.setdefault(record.hash, item_bundle(record, store.fields(item_hash)))
    shown = [for_requester(room.items.served(b, h), mode) for h, b in picked.items()]
    return {"items": pack(shown, cap, REPLY_BUDGET_BYTES)}


def sync_registrations(on_behind: OnBehind) -> dict[str, Registration]:
    """The four frame types sync answers. Log frames are open to every kind that may sync a log;
    `want_items` is content, so only members of a live room we are also a member of."""
    log_frames = {"kinds": SYNC_KINDS_LOG, "content": False}
    return {
        "heads": Registration(_heads(on_behind), **log_frames),
        "notify": Registration(_notify(on_behind), **log_frames),
        "want_entries": Registration(_want_entries, **log_frames),
        "want_items": Registration(_want_items, MEMBERS_ONLY, content=True),
    }
