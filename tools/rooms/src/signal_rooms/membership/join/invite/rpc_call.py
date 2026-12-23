"""Call an rpc method on a member's node, in a room we both belong to.

Part of membership/join/invite. The frame goes out in room `room_id`, where the receiver sees
us as a link-authenticated member, so the rpc policy needs no change for invites.
"""

from typing import Any

from signal_rooms.membership.join.deps import JoinDeps, JoinError
from signal_rooms.sidecar import SidecarError
from signal_rooms.wire import FrameError, encode_request, parse_reply

RPC_TIMEOUT_MS = 10_000
CARD_METHOD = "invite_card"  # we invite: the invitee stores a card
PASS_METHOD = "invite_pass"  # the invitee accepts: the inviter signs a pass


def call_rpc(
    deps: JoinDeps, node: str, room_id: str, method: str, args: dict[str, Any]
) -> dict[str, Any]:
    """Send one rpc and return its `result` object.

    Raises:
        JoinError: no link, the node didn't answer, or it refused (its words are kept).
    """
    link = deps.engine.link()
    if link is None:
        raise JoinError("The connection service isn't running.")
    try:
        frame = encode_request("rpc", room_id, {"method": method, "args": args})
        raw = link.send(node, frame, timeout_ms=RPC_TIMEOUT_MS)
        reply = parse_reply(raw["frame"], "rpc")
    except (SidecarError, FrameError, ValueError) as error:
        raise JoinError(f"Couldn't reach them: {error}") from error
    if not reply.ok or reply.body is None:
        raise JoinError(f"They said no: {reply.error or 'refused'}")
    return reply.body["result"]
