"""Rules for invites and join codes: who may make, revoke and use them."""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.roles import can_invite, is_member
from signal_rooms.log.rules.state import Code, Invite, RoomState


def code_usable(state: RoomState, code_hash: str, ts: int) -> str | None:
    """Why a code can't be used at `ts`, else None.

    A code from someone later kicked, demoted or who lost the grant stops working, so the
    author must still be able to invite *now* (spec 7.7 "Room identity and joining").
    """
    code = state.codes.get(code_hash)
    if code is None:
        return "no such join code"
    if code.revoked:
        return "join code was revoked"
    if ts > code.expires:
        return "join code expired"
    if not can_invite(state, code.author):
        return "the code's author can no longer invite"
    return None


def invite_usable(state: RoomState, invite_hash: str, ts: int) -> str | None:
    """Same as `code_usable`, for an invite by name."""
    invite = state.invites.get(invite_hash)
    if invite is None:
        return "no such invite"
    if ts > invite.expires:
        return "invite expired"
    if not can_invite(state, invite.author):
        return "the invite's author can no longer invite"
    return None


def _check_invite(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not can_invite(state, entry.author):
        return "author can't invite"
    if is_member(state, entry.body["invitee"]):
        return "invitee is already a member"
    return None


def _apply_invite(state: RoomState, entry: EntryView) -> RoomState:
    invite = Invite(
        entry.author, entry.body["invitee"], entry.body["expires"], entry.body["pass_key"]
    )
    return replace(state, invites={**state.invites, entry.hash: invite})


def _check_code_create(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    return None if can_invite(state, entry.author) else "author can't make codes"


def _apply_code_create(state: RoomState, entry: EntryView) -> RoomState:
    code = Code(entry.author, entry.body["code"], entry.body["expires"], entry.body["pass_key"])
    return replace(state, codes={**state.codes, entry.hash: code})


def _check_code_revoke(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not can_invite(state, entry.author):
        return "author can't revoke codes"
    code = state.codes.get(entry.body["code_entry"])
    if code is None:
        return "no such join code"
    return "join code already revoked" if code.revoked else None


def _apply_code_revoke(state: RoomState, entry: EntryView) -> RoomState:
    target = entry.body["code_entry"]
    return replace(state, codes={**state.codes, target: replace(state.codes[target], revoked=True)})


OPS: dict[str, OpRule] = {
    "invite": OpRule(_check_invite, _apply_invite),
    "code_create": OpRule(_check_code_create, _apply_code_create),
    "code_revoke": OpRule(_check_code_revoke, _apply_code_revoke),
}
