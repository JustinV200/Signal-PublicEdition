"""The entries a use of the recovery code names: the placed ones on other branches, so what its
signer had seen goes ahead of any entry someone dates back later."""

from signal_rooms.log.entries.fields import MAX_BESIDE
from signal_rooms.membership.log_copy import LoggedRoom


def owner_beside(room: LoggedRoom, parent: str, last: int | None = None) -> list[str]:
    """At most MAX_BESIDE hashes, sorted: the owner's first (log/recovery/voided.py leaves out one
    that isn't named), then the newest. Someone else's isn't listed if it is under one listed
    before it, or if it was signed on top of a refused entry: naming it would count as building on
    that one too, which could then beat what refused it. The placed ones further down are listed.
    `last`: leave out what was placed after it. The caller holds `room.lock`."""
    covered: set[str] = set()

    def cover(start: str | None) -> None:
        while start is not None and start not in covered:
            covered.add(start)
            record = room.log.get(start)
            start = record.body["parent"] if record else None

    def on_refused(at: str) -> bool:
        # Ends at the latest at the create entry: `parent`'s ancestors are covered.
        while at not in covered:
            if not room.view.is_placed(at):
                return True
            at = room.log.get(at).body["parent"]
        return False

    cover(parent)
    order = room.view.order if last is None else room.view.order[: last + 1]
    owner, named = room.view.current().owner, []
    order = sorted(order, key=lambda h: room.log.get(h).author == owner)  # keeps their order
    for entry_hash in reversed(order):
        if entry_hash in covered:
            continue
        if room.log.get(entry_hash).author != owner and on_refused(entry_hash):
            continue
        named.append(entry_hash)
        cover(entry_hash)
    return sorted(named[:MAX_BESIDE])
