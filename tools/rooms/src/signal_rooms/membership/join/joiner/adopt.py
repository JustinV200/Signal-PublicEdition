"""Adopt a join request we signed but never wrote down (a crash between signing and saving).

Part of membership/join/joiner. Without this the record stays at `summary`, so a cancel would
forget a request members can still vote on, and a confirm would sign a second one. Confirm,
decline and pairing all call `adopt_request` before they act. Also home to `drop_used_cards`,
since adopting a request uses up invite cards just as signing one does.
"""

import logging

from signal_rooms.membership.join.deps import JoinDeps, JoinError, open_room
from signal_rooms.membership.join.invite_cards import drop_room_cards
from signal_rooms.membership.join.joiner.backout import request_standing
from signal_rooms.membership.join.joiner.record import load_record, save_record

log = logging.getLogger(__name__)


def drop_used_cards(deps: JoinDeps, room_id: str) -> None:
    """A signed request uses up the room's invite cards. A failure only leaves them."""
    try:
        drop_room_cards(deps.state_dir, room_id)
    except (OSError, JoinError):
        log.warning("join: couldn't drop the used invite cards", exc_info=True)


def adopt_request(deps: JoinDeps, room_id: str) -> None:
    """Move a `summary` record to `requested` if the log holds our live request for its pass.

    The request must be pending, or admitted with us a member; be from this key and device; and
    carry this record's pass signature (so an earlier membership's request is never taken). An
    admitted one also becomes `requested`: `advance` then judges it like any other, and since we
    don't know what was shown, asks for a fresh confirm. The caller holds the join lock.
    """
    record = load_record(deps.state_dir, room_id)
    if record is None or record.stage != "summary":
        return
    room = open_room(deps, room_id)
    with room.lock:
        requests = room.view.current().requests
    for request, ours in requests.items():
        if ours.endpoint != deps.engine.own_node:
            continue
        if room.log.get(request).body["pass_sig"] != record.pass_sig:
            continue
        adopted = record.with_(stage="requested", request=request, requested_at=int(deps.clock()))
        if request_standing(deps, room_id, adopted) != "gone":  # also checks it is our key's
            save_record(deps.state_dir, room_id, adopted)
            drop_used_cards(deps, room_id)
            return
