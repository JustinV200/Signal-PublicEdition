"""Confirm joining: check what the joiner saw, take the email consent, sign the join request.

Part of membership/join/joiner. Two moments use it: the first confirm (stage `summary`) signs
the `join_request` (or `invite_accept`) with the host's pass and the pass's own ts; a re-confirm
(stage `confirm_again`, people joined before us) signs nothing, it only accepts the new summary.
Every confirm that goes through saves the email it consented to, so one that failed to save, or
belongs to an adopted request, is saved by confirming again.
Taking back a cancelled request (stage `withdrawn`), or confirming one still waiting, is checked
the same way, signs nothing, and is refused if the signed request names a higher mode than the
room has now.
The email is stored for email sync (A7) and is never sent from here.
"""

import re
from dataclasses import dataclass, replace
from typing import Any

from signal_rooms.log.rules.state import MODE_LEVELS
from signal_rooms.membership.entry_signer import EntryRefused, sign_and_append
from signal_rooms.membership.join.deps import (
    JoinDeps,
    JoinError,
    join_lock,
    open_room,
    own_name,
    refuse_if_member,
)
from signal_rooms.membership.join.joiner.adopt import adopt_request, drop_used_cards
from signal_rooms.membership.join.joiner.backout import request_standing, settle_withdrawn
from signal_rooms.membership.join.joiner.progress import advance, join_status
from signal_rooms.membership.join.joiner.record import JoinRecord, load_record, save_record
from signal_rooms.membership.join.summary import MODE_NAMES, TRUST_CONFIRM_TEXT, build_summary
from signal_rooms.pairing.host import PAIRED_TTL_S  # how long the inviter admits our node
from signal_rooms.store import StoreError, update_room_settings

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+")
_OP_BY_VIA = {"code": "join_request", "invite": "invite_accept"}
_REF_FIELD = {"code": "via", "invite": "invite"}


@dataclass(frozen=True)
class Confirmation:
    """What the joiner agreed to: the summary hash it saw, an email and the two ticks."""

    summary: str
    email: str | None
    email_consent: bool
    trust_confirm: bool


def _check_summary(deps: JoinDeps, room_id: str, confirmation: Confirmation) -> dict[str, Any]:
    """The fresh summary, once the joiner has confirmed exactly it (and, for Full trust, ticked)."""
    fresh = build_summary(deps, room_id)
    if confirmation.summary != fresh["hash"]:
        raise JoinError("The room changed since you looked; review it again.")
    if fresh["mode"] == "full_trust" and not confirmation.trust_confirm:
        raise JoinError(TRUST_CONFIRM_TEXT)
    return fresh


def _checked_email(confirmation: Confirmation) -> str:
    """The consented email, or JoinError (it is stored only once the request is signed)."""
    email = (confirmation.email or "").strip()
    if not email or not confirmation.email_consent:
        raise JoinError("Give an email address and agree to its use for email sync.")
    if not _EMAIL.fullmatch(email):
        raise JoinError("That doesn't look like an email address.")
    return email


def _save_given_email(deps: JoinDeps, room_id: str, confirmation: Confirmation) -> None:
    """Save the email a confirm that signs nothing came with, if it came with one."""
    if confirmation.email:
        _save_email(deps, room_id, _checked_email(confirmation))


def _save_email(deps: JoinDeps, room_id: str, email: str) -> None:
    """Store the email for email sync (never sent from here)."""
    try:
        update_room_settings(deps.state_dir, room_id, lambda s: replace(s, sync_email=email))
    except (StoreError, OSError) as error:
        raise JoinError(f"Your request was sent, but your email wasn't saved: {error}") from error


def _sign_request(deps: JoinDeps, room_id: str, record: JoinRecord, summary: dict) -> str:
    """Sign the join request with the host's pass, dated at the pass's own time.

    `summary` is the one `_check_summary` just passed: its hash and mode are what the joiner
    confirmed, so the mode caps what they are admitted at.
    """
    fields = {
        "endpoint": deps.engine.own_node,
        "name": own_name(deps),
        "summary": summary["hash"],
        "mode": summary["mode"],
        _REF_FIELD[record.via]: record.ref,
        "pass_sig": record.pass_sig,
    }
    try:
        return sign_and_append(
            deps.engine, deps.identity, room_id, _OP_BY_VIA[record.via], fields, record.pass_ts
        )
    except EntryRefused as error:
        what = "code" if record.via == "code" else "invite"
        raise JoinError(f"The {what} no longer works; ask for a new one. ({error})") from error


def confirm_join(deps: JoinDeps, room_id: str, confirmation: Confirmation) -> dict[str, Any]:
    """Confirm (first time) or re-confirm (people joined before us); returns the join status.

    Raises:
        JoinError: the room isn't ready, changed, needs the Full trust tick or an email, or the
            code or invite stopped working meanwhile (nothing is signed then).
    """
    open_room(deps, room_id)
    with join_lock(room_id):  # judge and write together; the worker's advance waits
        return _confirm(deps, room_id, confirmation)


def _take_back(
    deps: JoinDeps, room_id: str, record: JoinRecord, confirmation: Confirmation
) -> dict[str, Any]:
    """Confirm a request already signed (withdrawn, or asked again while it waits): if it is
    still pending it is valid, so queue it.

    The joiner confirms the room as it is now, like the first time. Nothing is signed, so the
    signed request keeps its mode: if that is above the room's mode now, it is refused (a later
    raise would admit them above what they just confirmed). A higher room mode than the signed
    one takes their opt-in.
    """
    if request_standing(deps, room_id, record) != "pending":
        settle_withdrawn(deps, room_id)  # it was settled meanwhile: leave or forget
        refuse_if_member(deps, room_id)  # let in without it (a reinstate): nothing to ask for
        raise JoinError("Your earlier request was settled; pair again to ask again.")
    fresh = _check_summary(deps, room_id, confirmation)
    room = open_room(deps, room_id)
    with room.lock:
        signed = room.view.current().requests[record.request].mode
    if MODE_LEVELS[signed] > MODE_LEVELS[fresh["mode"]]:
        raise JoinError(
            f"You asked to join this room at {MODE_NAMES[signed]}. Wait for the vote on that "
            "request, then ask again."
        )
    members = tuple(person["key"] for person in fresh["members"])
    save_record(deps.state_dir, room_id, record.with_(stage="requested", summary_members=members))
    _save_given_email(deps, room_id, confirmation)
    return join_status(deps, room_id)


def _confirm(deps: JoinDeps, room_id: str, confirmation: Confirmation) -> dict[str, Any]:
    adopt_request(deps, room_id)
    status = advance(deps, room_id)  # settle the stage first (a dropped request, a new member)
    record = load_record(deps.state_dir, room_id)
    if record is not None and record.stage == "withdrawn":
        return _take_back(deps, room_id, record, confirmation)
    if record is not None and record.stage in ("requested", "joined") and confirmation.email:
        if record.stage == "requested" and request_standing(deps, room_id, record) == "pending":
            return _take_back(deps, room_id, record, confirmation)
        if status["stage"] in ("syncing", "joined"):  # admitted: only the email is left to do
            _save_given_email(deps, room_id, confirmation)
            return join_status(deps, room_id)
    if record is None or record.stage not in ("summary", "confirm_again"):
        raise JoinError("You already asked to join this room.")
    if record.stage == "summary" and not status["log_ready"]:
        raise JoinError("The room's details are still loading; try again in a moment.")
    if record.stage == "summary" and deps.clock() - record.paired_at >= PAIRED_TTL_S:
        # The inviter stops admitting our node then, so the request would never be delivered.
        raise JoinError("Pair again with the code.")
    fresh = _check_summary(deps, room_id, confirmation)
    members = tuple(person["key"] for person in fresh["members"])
    if record.stage == "summary":
        _request(deps, room_id, record.with_(summary_members=members), confirmation, fresh)
    else:
        accepted = record.with_(stage="requested", summary_members=members)
        save_record(deps.state_dir, room_id, accepted)
        _save_given_email(deps, room_id, confirmation)
    return join_status(deps, room_id)


def _request(
    deps: JoinDeps, room_id: str, record: JoinRecord, confirmation: Confirmation, fresh: dict
) -> None:
    """Sign the join request and write it down at once; the email is saved only after that, so
    a failure there can't undo or hide a request members can already vote on."""
    email = _checked_email(confirmation)
    refuse_if_member(deps, room_id)
    request = _sign_request(deps, room_id, record, fresh)
    record = record.with_(stage="requested", request=request, requested_at=int(deps.clock()))
    save_record(deps.state_dir, room_id, record)
    drop_used_cards(deps, room_id)
    _save_email(deps, room_id, email)
