"""PairHost: the inviter's side of join codes, over the sidecar's rendezvous endpoints.

Part of pairing/. U13b calls `open_code` / `close_code` from its routes; the daemon's inbox loop
(U13a) passes every `via == "pair"` item to `handle`; the pairing worker calls `sweep`. One lock
covers all state: `handle` runs on the inbox thread, the rest on API and worker threads.
"""

import hmac
import logging
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from spake2 import SPAKE2_B, SPAKEError
from spake2.ed25519_basic import NotOnCurve

from signal_rooms.log.rules import PassClaim, sign_pass
from signal_rooms.pairing.attempts import CodeAttempts, Session
from signal_rooms.pairing.code import MAX_EXPIRY_S, MAX_OPEN_CODES, JoinCode
from signal_rooms.pairing.errors import PairingError
from signal_rooms.pairing.frames import PairRequest, encode_ok, parse_request
from signal_rooms.pairing.keys import (
    ID_INVITER,
    ID_JOINER,
    rendezvous_key,
    rendezvous_node_id,
    session_keys,
    spake_password,
)
from signal_rooms.pairing.payload import JoinPass, Offer, check_offer_size, seal
from signal_rooms.sidecar import PairLink, SidecarError
from signal_rooms.wire import encode_error

logger = logging.getLogger(__name__)

CLOSED_EXPIRED = "expired"
CLOSED_FAILED = "too many wrong tries"
# A joiner who confirmed a code counts as paired this long: it covers reading the pre-join
# summary before it signs its join_request (sync admits and serves it the log meanwhile).
PAIRED_TTL_S = 3600


@dataclass
class OpenCode:
    """One open code. `password` and `pass_key` (signs its join passes) stay in memory only."""

    public: str
    node_id: str
    password: bytes = field(repr=False)
    offer: Offer
    expires_at: int
    pass_key: Ed25519PrivateKey = field(repr=False)
    attempts: CodeAttempts = field(default_factory=CodeAttempts)
    closed_reason: str | None = None


class PairHost:
    """Opens and closes join codes and answers the joiners who find them."""

    def __init__(
        self,
        link: Callable[[], PairLink | None],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._link = link
        self._clock = clock
        self._lock = threading.Lock()
        self._codes: dict[str, OpenCode] = {}  # rendezvous node id -> code
        self._paired: dict[str, tuple[str, float]] = {}  # joiner node -> (room id, until)

    def open_code(
        self, code: JoinCode, offer: Offer, expires_at: int, pass_key: Ed25519PrivateKey
    ) -> str:
        """Open a rendezvous for `code`; returns its node id.

        `pass_key` is the private half of the code_create entry's `pass_key`: it signs a join
        pass for every joiner who confirms the code, and is never stored.

        Raises:
            ValueError: expiry not within (now, now + 24 h], offer too big, code already open,
                or 16 codes already open.
            PairingError: reason "unreachable" when the sidecar can't open it.
        """
        key = rendezvous_key(code.public)
        node_id = rendezvous_node_id(key)
        with self._lock:
            remaining = expires_at - self._clock()
            if not 0 < remaining <= MAX_EXPIRY_S:
                raise ValueError("a code must expire within the next 24 hours")
            check_offer_size(offer)
            if node_id in self._codes:
                raise ValueError("that code is already open")
            if sum(c.closed_reason is None for c in self._codes.values()) >= MAX_OPEN_CODES:
                raise ValueError(f"at most {MAX_OPEN_CODES} codes can be open at once")
            link = self._need_link()
            try:
                opened = link.rendezvous_open(key, math.ceil(remaining))
            except SidecarError as error:
                raise PairingError("unreachable", str(error)) from error
            if opened["node_id"] != node_id:
                self._close_rendezvous(opened["node_id"])
                raise PairingError("unreachable", "the sidecar opened a different endpoint")
            password = spake_password(code)
            self._codes[node_id] = OpenCode(
                code.public, node_id, password, offer, expires_at, pass_key
            )
        return node_id

    def close_code(self, public: str) -> bool:
        """Revoke a code now; False when it wasn't known."""
        node_id = rendezvous_node_id(rendezvous_key(public))
        with self._lock:
            state = self._codes.pop(node_id, None)
            if state is None:
                return False
            if state.closed_reason is None:
                self._close_rendezvous(node_id)
            return True

    def sweep(self) -> list[str]:
        """Close codes that ran out of guesses, expire old sessions, drop expired codes.

        Returns:
            The public parts of the codes that expired.
        """
        with self._lock:
            now = self._clock()
            self._paired = {n: p for n, p in self._paired.items() if now < p[1]}
            expired = []
            for node_id, state in list(self._codes.items()):
                self._settle(state, now)
                if now >= state.expires_at:
                    self._expire(state)
                    expired.append(state.public)
                    del self._codes[node_id]
            return expired

    def paired(self) -> dict[str, str]:
        """Joiner node id -> room id for joiners who confirmed a code in the last hour."""
        with self._lock:
            now = self._clock()
            return {n: room for n, (room, until) in self._paired.items() if now < until}

    def add_paired(self, node: str, room: str, ttl_s: float = PAIRED_TTL_S) -> None:
        """Count `node` as paired for `room` (as if it had confirmed a code) for `ttl_s`.

        Used for an invitee the host just signed a pass for, and by a joiner for its inviter.
        """
        with self._lock:
            self._paired[node] = (room, self._clock() + ttl_s)

    def codes(self) -> list[dict[str, Any]]:
        """Each known code's public part, node id, expiry, failed count and closed reason."""
        with self._lock:
            return [
                {
                    "public": c.public,
                    "room": c.offer.room,
                    "code_entry": c.offer.code_entry,
                    "node_id": c.node_id,
                    "expires_at": c.expires_at,
                    "failed": c.attempts.failed,
                    "closed_reason": c.closed_reason,
                }
                for c in self._codes.values()
            ]

    def handle(self, item: dict) -> bytes:
        """Answer one inbox item (`via == "pair"`) with a reply frame; never raises."""
        try:
            request = parse_request(item["frame"])
            with self._lock:
                return self._answer(request, item["rendezvous"], item["node_id"])
        except PairingError as error:
            return encode_error(error.words or "refused")
        except Exception:  # a bad stranger must never crash the inbox loop
            logger.exception("pairing request failed")
            return encode_error("pairing failed")

    def _answer(self, request: PairRequest, rendezvous: str, joiner: str) -> bytes:
        state = self._codes.get(rendezvous)
        now = self._clock()
        if state is not None:
            self._settle(state, now)
        if state is None or state.closed_reason is not None:
            raise PairingError("refused", "that code isn't open")
        if now >= state.expires_at:
            self._expire(state)
            raise PairingError("refused", "that code has expired")
        key = (joiner, request.sid)
        if request.t == "pake1":
            return self._pake1(state, key, request.data, now)
        return self._pake2(state, key, request, now)

    def _pake1(self, state: OpenCode, key: tuple[str, str], msg: bytes, now: float) -> bytes:
        known = state.attempts.sessions.get(key)
        if known is not None:  # the sidecar may deliver a request twice
            if known.msg != msg:
                raise PairingError("refused", "that session already started")
            return known.first_reply
        if not state.attempts.can_start():
            raise PairingError("refused", "busy, try again")
        spake = SPAKE2_B(state.password, idA=ID_JOINER, idB=ID_INVITER)
        mine = spake.start()
        try:
            shared = spake.finish(msg)
        except (SPAKEError, ValueError, NotOnCurve) as error:
            raise PairingError("refused", "bad pairing message") from error
        keys = session_keys(shared, state.node_id, key[0], key[1])
        reply = encode_ok({"msg": mine, "confirm": keys.confirm_inviter})
        state.attempts.sessions[key] = Session(msg, keys, now, reply)
        return reply

    def _pake2(
        self, state: OpenCode, key: tuple[str, str], request: PairRequest, now: float
    ) -> bytes:
        confirm = request.data
        session = state.attempts.sessions.get(key)
        if session is None:
            raise PairingError("refused", "no such session")
        good = hmac.compare_digest(confirm, session.keys.confirm_joiner)
        if session.sealed_reply is not None:  # a repeat of a confirmed session
            if not good:
                raise PairingError("refused", "wrong confirmation")
            return session.sealed_reply
        if not good:
            state.attempts.fail(key)
            self._settle(state, now)
            raise PairingError("refused", "wrong code")
        self._paired[key[0]] = (state.offer.room, now + PAIRED_TTL_S)
        # The pass binds the code, the joiner's key and its link-authenticated node (key[0]).
        claim = PassClaim(
            state.offer.room, state.offer.code_entry, request.joiner, key[0], int(now)
        )
        join_pass = JoinPass(claim.ts, sign_pass(state.pass_key, claim))
        nonce, sealed = seal(state.offer, join_pass, session.keys.seal)
        session.sealed_reply = encode_ok({"nonce": nonce, "sealed": sealed})
        return session.sealed_reply

    def _settle(self, state: OpenCode, now: float) -> None:
        """Expire old sessions, then close the code if its guesses are used up."""
        state.attempts.expire(now)
        if state.closed_reason is None and state.attempts.closed:
            state.closed_reason = CLOSED_FAILED
            self._close_rendezvous(state.node_id)

    def _expire(self, state: OpenCode) -> None:
        """Close a code that passed its expiry (sticky, so a clock step back can't reopen it)."""
        if state.closed_reason is None:
            self._close_rendezvous(state.node_id)
        state.closed_reason = CLOSED_EXPIRED

    def _need_link(self) -> PairLink:
        link = self._link()
        if link is None:
            raise PairingError("unreachable", "the connection service isn't running")
        return link

    def _close_rendezvous(self, node_id: str) -> None:
        link = self._link()
        if link is None:
            return  # the sidecar is down, so its endpoints are too
        try:
            link.rendezvous_close(node_id)
        except SidecarError:
            logger.warning("couldn't close rendezvous %s; its ttl will", node_id[:12])
