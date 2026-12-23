"""The recovery hook: wires the signature and spent-code checks into the room rules.

Part of log/recovery. `ROOM_RULES` is the one rules object every later unit imports.
"""

from signal_rooms.log.recovery.contested import is_contested
from signal_rooms.log.recovery.signature import recovery_sig_problem
from signal_rooms.log.recovery.spent import ROTATE, spent_problem
from signal_rooms.log.recovery.voided import voided
from signal_rooms.log.rules import EntryView, Hooks, RoomRules, RoomState


def recovery_check(state: RoomState, entry: EntryView) -> str | None:
    """Why this recovery-key op isn't allowed (spec 7.7), or None.

    A rotate must build on the last rotate, transfer or succession; a transfer, step-down or
    owner leave must carry a good signature by the current recovery key. Then the spent-code
    rule (spent.py) decides between competing uses of one code.
    """
    if entry.body["op"] == ROTATE:
        epoch = state.owner_epoch
        if epoch is None or not entry.saw(epoch):
            return "the rotate's parent is before the last rotate, transfer or succession"
    else:
        problem = recovery_sig_problem(state, entry)
        if problem:
            return problem
    return spent_problem(state, entry)


ROOM_RULES = RoomRules(Hooks(recovery=recovery_check, voided=voided, contested=is_contested))
