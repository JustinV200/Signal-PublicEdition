"""A leaver's own concurrent entries never place after its leave (spec 7.7 Forks, U13a round 11).

Without leave ranking first, a leaver could grind entries on the leave's parent whose hashes sort
below the leave's hash; they would place first, while it was still a member, and sync's cap on a
departed key's entries would not hold.
"""

from functools import partial

from fakes.sync_room import RoomLog, new_signer, node_id, signed_entry

from signal_rooms.log import LOG_KIND
from signal_rooms.log.order import replay
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.signing import verify_record

GRIND_ENTRIES = 5
FIRST_GRIND_SEQ = 10


def test_leaver_grind_never_placed():
    a, b, c = (new_signer(i) for i in (1, 2, 3))
    log = RoomLog(a)
    log.join(b, [a])
    log.join(c, [a, b])
    before = log.head
    leave, leave_hash = signed_entry(c, log, before, 2, "leave", last_aseq=None, last_item=None)
    records, parent, nonce = [leave], before, 0
    for index in range(GRIND_ENTRIES):  # a chain whose every hash sorts below the leave's
        while True:
            nonce += 1
            grind, grind_hash = signed_entry(
                c, log, parent, FIRST_GRIND_SEQ + index, "device_rebind", endpoint=node_id(nonce)
            )
            if grind_hash < leave_hash:
                break
        records.append(grind)
        parent = grind_hash
    verify = partial(verify_record, kind=LOG_KIND)
    result = replay([verify(r) for r in [*log.records(), *records]], ROOM_RULES)
    assert leave_hash in result.order
    assert not {verify(r).hash for r in records[1:]} & set(result.order)
    assert c.pub not in result.state.members
