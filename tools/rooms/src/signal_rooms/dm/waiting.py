"""The worker's pass over direct messages: send cards again, settle a double start, make folders.

Part of dm/. If both people started one at once, both clicked, so no more clicks are needed: the
one with the lower room id stays, and both PCs pick the same. Nothing is lost, because nobody can
write before both are in.
"""

import logging
from typing import Any

from signal_rooms.dm.cards import is_cancelled
from signal_rooms.dm.folder import make_folders
from signal_rooms.dm.known import OPEN, WAITING, Dm, admin_of, load_dms
from signal_rooms.dm.requests import drop_request, load_requests
from signal_rooms.dm.start import DM_LOCK, accept, send_card
from signal_rooms.membership import admin
from signal_rooms.membership.join import JoinDeps, shared_people
from signal_rooms.store import counts_as_blocked

log = logging.getLogger(__name__)
SEND_FOR_S = 14 * 86400  # a waiting direct message older than this isn't offered any more


def tick_dms(deps: JoinDeps) -> None:
    """One pass; one bad direct message never stops the others."""
    make_folders(deps)  # first: an unreadable requests file must not stop it
    _drop_cancelled(deps)
    people = shared_people(deps, {deps.own_key})
    for dm in load_dms(deps):
        if dm.status != WAITING or not dm.ours:
            continue
        try:
            with DM_LOCK:
                wanted = _settle(deps, dm)
            if wanted is not None:
                _send_again(deps, dm, people.get(dm.entry.dm), wanted)
        except Exception:  # one bad room must not stop the others
            log.exception("dm: %s failed", dm.entry.room_id[:12])
    _drop_answered(deps)


def _drop_cancelled(deps: JoinDeps) -> None:
    """Forget the requests their authors have ended, so they leave the list."""
    for request in load_requests(deps.state_dir, deps.clock()):
        blocked = counts_as_blocked(deps.state_dir, request["author"])  # not contacted
        if not blocked and is_cancelled(deps, request):
            drop_request(deps.state_dir, request["room"], deps.clock())


def _send_again(deps: JoinDeps, dm: Dm, person: dict[str, Any] | None, wanted: bool) -> None:
    """The card again, if we still share a room: while the direct message is young, or `wanted`."""
    young = deps.clock() - dm.entry.added_at < SEND_FOR_S
    if person and (young or wanted):
        send_card(deps, dm.entry.room_id, person)


def _settle(deps: JoinDeps, dm: Dm) -> bool | None:
    """Handle a double start of our waiting `dm`. Call under DM_LOCK.

    Returns:
        None if no card is to be sent, else whether to send it whatever its age.
    """
    partner = dm.entry.dm
    if counts_as_blocked(deps.state_dir, partner):
        return None
    # Read again: they may have accepted while earlier cards were being sent.
    dms = load_dms(deps, partner)
    if not any(d.entry.room_id == dm.entry.room_id and d.status == WAITING for d in dms):
        return None
    if any(other.status == OPEN for other in dms):
        _drop_ours(deps, dm)  # theirs is open already (we stopped half-way last time)
        return None
    request = _request_from(deps, partner)
    if request is None:
        return False
    if request["room"] > dm.entry.room_id:
        # Ours stays and they will join it, so they need our card, however old it is.
        drop_request(deps.state_dir, request["room"], deps.clock())
        return True
    accept(deps, request)
    _drop_ours(deps, dm)
    return None


def _request_from(deps: JoinDeps, person: str) -> dict[str, Any] | None:
    requests = load_requests(deps.state_dir, deps.clock())
    return next((r for r in requests if r["author"] == person), None)


def _drop_ours(deps: JoinDeps, dm: Dm) -> None:
    """End our waiting direct message (nobody can have written in it). It stays in the index, so
    the other side can still learn that it ended."""
    admin.leave_room(admin_of(deps), dm.entry.room_id, False)


def _drop_answered(deps: JoinDeps) -> None:
    """Forget a late card of a double start: we are already in the one with the lower id."""
    opened = {}
    for dm in load_dms(deps):
        if dm.status == OPEN:
            opened.setdefault(dm.entry.dm, []).append(dm.entry.room_id)
    for request in load_requests(deps.state_dir, deps.clock()):
        rooms = opened.get(request["author"])
        if rooms and min(rooms) <= request["room"]:
            drop_request(deps.state_dir, request["room"], deps.clock())
