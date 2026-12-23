"""Accept or decline an invite card.

Part of membership/join/invite. Accepting asks the inviter's daemon (over rpc, in the room we
share) for a join pass, then starts the normal join flow with it: summary, `invite_accept`
(signed on confirm, with the pass's ts), the members' vote. Accepting needs the inviter online.
"""

from typing import Any

from signal_rooms.checks import CheckError, check_object, int_field
from signal_rooms.log.entries.fields import PASS_SIG
from signal_rooms.membership.join.deps import JoinDeps, JoinError
from signal_rooms.membership.join.invite.rpc_call import PASS_METHOD, call_rpc
from signal_rooms.membership.join.invite_cards import drop_card, get_card
from signal_rooms.membership.join.joiner import Invitation, start_join
from signal_rooms.pairing import JoinPass

_NO_CARD = "No such invite."
_PASS_RESULT = {"ts": int_field(), "sig": PASS_SIG}


def accept_invite(deps: JoinDeps, invite: str, inviter: str | None = None) -> dict[str, Any]:
    """Ask the inviter for a pass and start joining; returns the join status.

    Raises:
        JoinError: no such card (or several inviters and none named), the inviter didn't
            answer or said no, or the join can't start (already in or asked).
            The card stays until the request is signed (joiner/confirm.py), so a review can be
            left and started again with a new pass.
    """
    card = get_card(deps.state_dir, invite, inviter)
    if card is None:
        raise JoinError(_NO_CARD)
    args = {"room": card["room"], "invite": invite}
    result = call_rpc(deps, card["inviter_node"], card["via_room"], PASS_METHOD, args)
    try:
        passed = check_object(result, _PASS_RESULT, what="pass")
    except CheckError as error:
        raise JoinError(f"The inviter's pass was bad: {error}") from error
    invitation = Invitation(
        card["room"], card["create"], "invite", invite, card["inviter_node"],
        card["inviter_identity"], JoinPass(passed["ts"], passed["sig"]),
    )  # fmt: skip
    return start_join(deps, invitation)


def decline_invite(deps: JoinDeps, invite: str, inviter: str | None = None) -> dict[str, Any]:
    """Forget the card (the invite itself stays in the log until it expires).

    Raises:
        JoinError: no such card.
    """
    if not drop_card(deps.state_dir, invite, inviter):
        raise JoinError(_NO_CARD)
    return {"declined": invite}
