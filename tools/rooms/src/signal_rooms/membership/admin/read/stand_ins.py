"""Trial versions of an action a preview checks, and what else they would change.

Part of membership/admin/read; preview.py calls it. An action that needs the recovery code is tried
with made-up recovery signatures, which only that replay accepts.
"""

import base64
import secrets
from dataclasses import replace
from functools import partial

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.log.recovery import new_recovery, recovery_check
from signal_rooms.log.recovery.voided import voided
from signal_rooms.log.rules import EntryView, Hooks, RoomRules, RoomState
from signal_rooms.membership.entry_judge import Change
from signal_rooms.membership.entry_signer import Draft, EntryRefused, plan_entry
from signal_rooms.membership.log_copy import LogCopy
from signal_rooms.sync import OpenRoom

SIGNATURE_BYTES = 64
# The log settles some ties by an entry's hash, which the real recovery signature will change. So
# several stand-ins are tried, and the preview shows everything any of them would change. Each gets
# a full search of its own: one cut short would warn of what won't happen, or hide what will. So a
# hostile log can make a preview take STAND_INS * MAX_TRIALS replays, all outside the room's lock.
STAND_INS = 3


def _with_stand_in_code(room: OpenRoom, draft: Draft) -> Draft:
    """`draft` with a made-up recovery signature, and rules that take that one signature as good,
    so everything but the code itself can be checked before it is typed."""
    sig = base64.b64encode(secrets.token_bytes(SIGNATURE_BYTES)).decode()
    current = room.view.current().recovery_key or new_recovery().commit

    def check(state: RoomState, entry: EntryView) -> str | None:
        is_ours = (entry.body.get("recovery_sig") or {}).get("sig") == sig
        return None if is_ours else recovery_check(state, entry)

    return replace(
        draft,
        finish=lambda body: {**body, "recovery_sig": {**current, "sig": sig}},
        rules=RoomRules(Hooks(recovery=check, voided=partial(voided, trusted=sig))),
    )


def changes_of(room: LogCopy, key: Ed25519PrivateKey, drafts: list[Draft]) -> list[Change]:
    """What else any of `drafts` (versions of one action) would change, each change once.

    Raises:
        EntryRefused: the first draft is refused. A later one is an extra look at the ties: if
            only that is refused, the action may still work, and says so itself if it doesn't.
    """
    found: dict[tuple, Change] = {}
    for draft in drafts:
        try:
            planned = plan_entry(room, key, draft)
        except EntryRefused:
            if draft is drafts[0]:
                raise
            continue
        found |= {change.fact: change for change in planned.changes}
    return list(found.values())


def with_stand_in_codes(room: OpenRoom, draft: Draft) -> list[Draft]:
    """STAND_INS versions of `draft`, each with its own made-up signature; the caller holds the
    lock."""
    return [_with_stand_in_code(room, draft) for _ in range(STAND_INS)]
