"""Rules for joining: requests, unanimous approval, denial and override."""

from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks, OpRule
from signal_rooms.log.rules.ops.invites import code_usable, invite_usable
from signal_rooms.log.rules.ops.member_edit import admit
from signal_rooms.log.rules.roles import can_override, is_member
from signal_rooms.log.rules.state import (
    STATUS_ADMITTED,
    STATUS_DENIED,
    STATUS_PENDING,
    JoinRequest,
    RoomState,
)

OLDER_THAN_CUTOFF = "the request is older than the author's last kick or leave"


def _open_request(state: RoomState, entry: EntryView) -> tuple[JoinRequest | None, str | None]:
    """The pending request an approve/deny/override names, or why it can't be used."""
    request = state.requests.get(entry.body["request"])
    if request is None:
        return None, "no such join request"
    if request.status != STATUS_PENDING:
        return None, f"join request already {request.status}"
    return request, None


def _new_request(state: RoomState, entry: EntryView) -> RoomState:
    """Record a request; the owner and every member it was signed after must approve (or an override
    admits).

    Whoever let in was on another branch is asked too if their own request is older by place and
    date. Someone let in beside it isn't, even if ordered first: they may see its joiner as a member
    already and never vote. The owner always is, and a new owner in their place (requests.py), so a
    request signed on an old parent gets nobody in without one.
    Closing the joiner's older one is up to requests.py.
    """
    # The mode isn't checked against the room's: a request may race a mode change.
    body = entry.body
    voters = frozenset(
        key
        for key in state.members
        if key == state.owner
        or entry.sits_on(state.admitted[key])
        or entry.sits_on_vote(state.admitted[key])
        or entry.is_newer_than(state.admitted[key])
    )
    request = JoinRequest(entry.author, body["endpoint"], voters, body["mode"], body["seq"])
    return replace(state, requests={**state.requests, entry.hash: request})


def _joiner_problem(state: RoomState, entry: EntryView) -> str | None:
    """Why this key can't ask to join here, whatever its code or invite, or None."""
    if is_member(state, entry.author):
        return "author is already a member"
    cutoff = state.cutoffs.get(entry.author)
    if cutoff is not None and not entry.sits_on(cutoff.entry):
        return OLDER_THAN_CUTOFF
    return None


def _check_join_request(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    problem = _joiner_problem(state, entry) or code_usable(
        state, entry.body["via"], entry.body["ts"]
    )
    if problem:
        return problem
    return hooks.join_pass(state.codes[entry.body["via"]].pass_key, entry.author, entry.body)


def _check_invite_accept(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    invite = state.invites.get(entry.body["invite"])
    if invite is None:
        return "no such invite"
    if invite.invitee != entry.author:
        return "only the invitee can accept"
    problem = _joiner_problem(state, entry) or invite_usable(
        state, entry.body["invite"], entry.body["ts"]
    )
    if problem:
        return problem
    return hooks.join_pass(invite.pass_key, entry.author, entry.body)


def _check_vote(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    request, problem = _open_request(state, entry)
    if request is None:
        return problem
    if entry.author not in request.voters:
        return "author wasn't a member when the request was made"
    return "author already voted" if entry.author in request.approvals else None


def _check_deny(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    # Whatever the order: else a voter could date back a deny and undo an admission they approved,
    # with all that was built on it.
    if entry.also_approved(entry.body["request"]):
        return "author already voted"
    return _check_vote(state, entry, hooks)


def _set_request(state: RoomState, entry: EntryView, request: JoinRequest) -> RoomState:
    return replace(state, requests={**state.requests, entry.body["request"]: request})


def _admit_request(state: RoomState, entry: EntryView, done: JoinRequest) -> RoomState:
    """Record `done` as the named request and make its joiner a member, admitted by the request
    (not by this vote: a late entry can re-order the votes, and so which one completes it)."""
    state = _set_request(state, entry, done)
    return admit(state, done.joiner, entry.body["request"], done.endpoint, done.mode)


def _apply_approve(state: RoomState, entry: EntryView) -> RoomState:
    request = state.requests[entry.body["request"]]
    approvals = request.approvals | {entry.author}
    if approvals != request.voters:
        return _set_request(state, entry, replace(request, approvals=approvals))
    done = replace(request, approvals=approvals, status=STATUS_ADMITTED)
    return _admit_request(state, entry, done)


def _apply_deny(state: RoomState, entry: EntryView) -> RoomState:
    request = state.requests[entry.body["request"]]
    return _set_request(state, entry, replace(request, status=STATUS_DENIED))


def _check_override(state: RoomState, entry: EntryView, hooks: Hooks) -> str | None:
    if not can_override(state, entry.author):
        return "author can't override joins"
    return _open_request(state, entry)[1]


def _apply_override(state: RoomState, entry: EntryView) -> RoomState:
    request = state.requests[entry.body["request"]]
    return _admit_request(state, entry, replace(request, status=STATUS_ADMITTED))


OPS: dict[str, OpRule] = {
    "join_request": OpRule(_check_join_request, _new_request),
    "invite_accept": OpRule(_check_invite_accept, _new_request),
    "approve": OpRule(_check_vote, _apply_approve),
    "deny": OpRule(_check_deny, _apply_deny),
    "override": OpRule(_check_override, _apply_override),
}
