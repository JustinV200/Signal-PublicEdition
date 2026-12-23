"""join_with_code: the joiner's side. Type a code, get the room offer, over iroh only.

Part of pairing/. Dials the code's rendezvous by node id (the code names no address), runs the
PAKE as SPAKE2_A, checks the inviter's confirm tag before sending its own, then opens and
verifies the sealed offer. A wrong secret fails at the first check and sends nothing more.
"""

import hmac
import secrets
import time
from dataclasses import dataclass

from spake2 import SPAKE2_A, SPAKEError
from spake2.ed25519_basic import NotOnCurve

from signal_rooms.pairing.code import parse_code
from signal_rooms.pairing.errors import PairingError
from signal_rooms.pairing.frames import encode_pake1, encode_pake2, parse_reply
from signal_rooms.pairing.keys import (
    ID_INVITER,
    ID_JOINER,
    rendezvous_key,
    rendezvous_node_id,
    session_keys,
    spake_password,
)
from signal_rooms.pairing.payload import Paired, open_offer
from signal_rooms.sidecar import PairLink, SidecarError

SID_BYTES = 16


@dataclass(frozen=True)
class Joiner:
    """This install as a joiner: its node id (bound into the session keys) and identity key."""

    node_id: str
    identity: str


@dataclass(frozen=True)
class JoinOptions:
    """How long to keep dialling (the rendezvous may not be findable yet) and how often."""

    timeout_s: float = 60.0
    retry_s: float = 2.0


DEFAULT_OPTIONS = JoinOptions()


def _dial(
    link: PairLink, node_id: str, frame: bytes, t: str, options: JoinOptions
) -> dict[str, bytes]:
    """Send `frame` to the rendezvous, retrying while it can't be reached; the parsed reply.

    Both frames are safe to resend (the host caches replies by session id).
    """
    deadline = time.monotonic() + options.timeout_s
    while True:
        try:
            reply = link.rendezvous_dial(node_id, frame)
            return parse_reply(reply["frame"], t)
        except SidecarError as error:
            if time.monotonic() + options.retry_s > deadline:
                raise PairingError("unreachable", f"couldn't reach the host: {error}") from error
        time.sleep(options.retry_s)


def join_with_code(
    link: PairLink, joiner: Joiner, code_text: str, options: JoinOptions = DEFAULT_OPTIONS
) -> Paired:
    """Pair from a typed code and return the host's verified offer and the join pass for us.

    Args:
        link: This install's sidecar link.
        joiner: This install's node id (bound into the session keys) and identity key.
        code_text: The typed code, any case and spacing.
        options: Dial timeout and retry gap.

    Raises:
        PairingError: "format" (not a code), "unreachable", "wrong_code" (the secret part is
            wrong), "refused" (the host said no), "bad_payload" (the offer failed its checks).
    """
    code = parse_code(code_text)
    node_id = rendezvous_node_id(rendezvous_key(code.public))
    sid = secrets.token_hex(SID_BYTES)
    spake = SPAKE2_A(spake_password(code), idA=ID_JOINER, idB=ID_INVITER)
    first = encode_pake1(sid, spake.start())
    reply = _dial(link, node_id, first, "pake1", options)
    try:
        shared = spake.finish(reply["msg"])
    except (SPAKEError, ValueError, NotOnCurve) as error:
        raise PairingError("refused", "the host sent a bad pairing message") from error
    keys = session_keys(shared, node_id, joiner.node_id, sid)
    if not hmac.compare_digest(reply["confirm"], keys.confirm_inviter):
        raise PairingError("wrong_code", "that code's secret part is wrong")
    second = encode_pake2(sid, keys.confirm_joiner, joiner.identity)
    sealed = _dial(link, node_id, second, "pake2", options)
    return open_offer(sealed["nonce"], sealed["sealed"], keys.seal)
