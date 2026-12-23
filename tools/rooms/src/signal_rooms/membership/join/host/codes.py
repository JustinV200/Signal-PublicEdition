"""Join codes: make one (shown once), revoke one, list the live ones, close or revoke dead ones.

Part of membership/join/host. A code is two things: a `code_create` log entry (public part hash,
expiry, a pass key's public half) and an open rendezvous on this install's PairHost, which holds
the code's secret and the pass key's private half in memory only (D4: a restart ends the
rendezvous; make a new code). Order matters (D10): the entry is signed but not stored, the
rendezvous is opened, then the entry is appended; if the append fails the rendezvous is closed.
"""

import logging
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from signal_rooms.log.rules import can_invite
from signal_rooms.membership.entry_signer import EntryRefused, draft_entry, sign_and_append
from signal_rooms.membership.join.deps import JoinDeps, JoinError, open_room
from signal_rooms.membership.join.summary import person_maker
from signal_rooms.pairing import (
    DEFAULT_EXPIRY_S,
    EXPIRY_PRESETS_S,
    Offer,
    PairingError,
    new_code,
    public_hash,
)

log = logging.getLogger(__name__)


def _open_row(deps: JoinDeps, code_entry: str) -> dict[str, Any] | None:
    """The pairing host's row for a code of ours that is still open, else None."""
    rows = (r for r in deps.host.codes() if r["code_entry"] == code_entry)
    return next((r for r in rows if r["closed_reason"] is None), None)


def make_code(deps: JoinDeps, room_id: str, expires_s: int = DEFAULT_EXPIRY_S) -> dict[str, Any]:
    """Make a join code for the room: `{"code", "public", "code_entry", "expires_at"}`.

    The code text is returned once and stored nowhere.

    Raises:
        JoinError: the expiry isn't a preset, we can't make codes, or the sidecar is down.
    """
    if expires_s not in EXPIRY_PRESETS_S:
        raise JoinError("A code lasts 15 minutes, 1 hour or 24 hours.")
    room = open_room(deps, room_id)
    code, pass_key = new_code(), Ed25519PrivateKey.generate()
    now = int(deps.clock())
    expires = now + expires_s
    fields = {
        "code": public_hash(code.public),
        "expires": expires,
        "pass_key": pass_key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex(),
    }
    with room.lock:  # one lock from signing to append, so nothing slips between them
        try:
            record = draft_entry(room, deps.identity.identity_key, "code_create", fields, now)
        except EntryRefused as error:
            raise JoinError(str(error)) from error
        create = room.log.get(room_id)
        offer = Offer(room_id, create.to_json(), record.hash, deps.engine.own_node, deps.own_key)
        try:
            deps.host.open_code(code, offer, expires, pass_key)
        except (PairingError, ValueError) as error:
            raise JoinError(getattr(error, "words", "") or str(error)) from error
        try:
            deps.engine.append_entry(room_id, record.to_json())
        except (ValueError, OSError) as error:
            deps.host.close_code(code.public)  # no entry, so no use for the rendezvous
            raise JoinError(f"Couldn't store the code: {error}") from error
    return {
        "code": code.text,
        "public": code.public,
        "code_entry": record.hash,
        "expires_at": expires,
    }


def revoke_code(deps: JoinDeps, room_id: str, code_entry: str) -> dict[str, Any]:
    """Log a `code_revoke`, then close the code's rendezvous if this install holds it.

    Returns:
        `{"revoked": entry hash, "closed_here": bool}`.

    Raises:
        JoinError: the rules refuse (not allowed, unknown or already revoked code).
    """
    try:
        entry = sign_and_append(
            deps.engine, deps.identity, room_id, "code_revoke", {"code_entry": code_entry},
            int(deps.clock()),
        )  # fmt: skip
    except EntryRefused as error:
        raise JoinError(str(error)) from error
    row = _open_row(deps, code_entry)
    return {"revoked": entry, "closed_here": bool(row and deps.host.close_code(row["public"]))}


def list_codes(deps: JoinDeps, room_id: str) -> list[dict[str, Any]]:
    """The room's live codes, soonest to expire first (the public part only if open here)."""
    room = open_room(deps, room_id)
    now = deps.clock()
    who = person_maker(deps, room)
    with room.lock:
        state = room.view.current()
        live = [
            (h, c)
            for h, c in state.codes.items()
            if not c.revoked and c.expires > now and can_invite(state, c.author)
        ]
    rows = []
    for code_entry, code in sorted(live, key=lambda item: item[1].expires):
        row = _open_row(deps, code_entry)
        rows.append(
            {
                "code_entry": code_entry,
                "author": who(code.author),
                "expires": code.expires,
                "seconds_left": int(code.expires - now),
                "open_here": row is not None,
                "public": row["public"] if row else None,
                "failed": row["failed"] if row else None,
            }
        )
    return rows


def _is_dead(deps: JoinDeps, row: dict[str, Any]) -> bool:
    """Whether an open code's room is gone, its entry is unplaced or revoked, or its author
    can't invite any more."""
    room = deps.engine.rooms.get(row["room"])
    if room is None:
        return True
    with room.lock:  # make_code holds this lock until its entry is stored
        state = room.view.current()
        code = state.codes.get(row["code_entry"])
        return code is None or code.revoked or not can_invite(state, code.author)


def close_dead_codes(deps: JoinDeps) -> list[str]:
    """Close every open code the log has revoked or whose author can no longer invite.

    Returns the public parts closed.
    """
    open_rows = [r for r in deps.host.codes() if r["closed_reason"] is None]
    return [
        r["public"] for r in open_rows if _is_dead(deps, r) and deps.host.close_code(r["public"])
    ]


def revoke_expired_codes(deps: JoinDeps) -> list[str]:
    """Sign a `code_revoke` for each of our codes that ran out, so passes made earlier stop
    working too (the rules check a pass at its own time, not now). Returns the entries signed.

    One bad room never stops the rest; a refusal is dropped (it is tried again next tick).
    """
    now, signed = int(deps.clock()), []
    for room in deps.engine.rooms.all():
        if room.index_status != "member" or room.view.room_id is None:
            continue
        with room.lock:
            state = room.view.current()
            stale = [
                h
                for h, c in state.codes.items()
                if c.author == deps.own_key and not c.revoked and c.expires < now
            ]
            if not can_invite(state, deps.own_key):
                continue
        for code_entry in stale:
            try:
                signed.append(revoke_code(deps, room.room_id, code_entry)["revoked"])
            except (JoinError, ValueError, OSError) as error:
                log.info("join: can't revoke expired code in %s: %s", room.room_id[:12], error)
    return signed
