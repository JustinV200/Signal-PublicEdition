"""Scenario pairing: B joins A's room from a typed code alone, over real iroh links.

A runs a PairHost in this process and a thread answers its sidecar inbox's `pair` items (A's
daemon doesn't poll the inbox yet; once it does, the join scenario of U13b supersedes this).
Checks: B learns the room id and A's real node id and identity from the code, then greets that
node id and sees the same fingerprint; a wrong secret is refused and the right code still
works; three unconfirmed tries close a code; a revoked code is gone.
"""

import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from installs import Check, Cluster
from proof_install import Install
from remote.calls import public_keys, sidecar_link
from two_installs import greet

from signal_rooms.daemon.client import DaemonError
from signal_rooms.identity import fingerprint
from signal_rooms.log import LOG_KIND, EntryHeader, make_entry_body
from signal_rooms.pairing import (
    Joiner,
    JoinOptions,
    Offer,
    PairHost,
    PairingError,
    join_with_code,
    new_code,
    public_hash,
)
from signal_rooms.sidecar import SidecarError
from signal_rooms.signing import sign_record

INSTALLS = ("a", "b")
# A's inbox is read by this scenario's own pump, so A's daemon must not run sync.
EXTRA_ENV = {"SIGNAL_ROOMS_SYNC_OFF": "1"}
CODE_LIFE_S = 3600
SESSION_PASS_S = 61  # past the host's pending-session timeout
# Dialling a just-opened rendezvous may wait for discovery to catch up.
FOUND = JoinOptions(timeout_s=90.0, retry_s=2.0)
GONE = JoinOptions(timeout_s=8.0, retry_s=1.0)


class Pump:
    """Answers every pair item on A's sidecar inbox with the host's reply, on a thread."""

    def __init__(self, link, host: PairHost) -> None:
        self._link, self._host = link, host
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._link.inbox_next(1000)
                if item is not None:
                    self._link.inbox_reply(item["id"], self._host.handle(item))
            except SidecarError:
                time.sleep(0.2)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(5)


def make_offer(a: Install, code_public: str) -> Offer:
    """An offer for a throwaway room "created" by a throwaway key, hosted by install A."""
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    fields = {
        "name": "Proof room",
        "mode": "full_trust",
        "recovery_key": {"alg": "ed25519", "v": 1, "public_key": public},
        "endpoint": a.node_id,
    }
    body = make_entry_body("create", EntryHeader(None, None, 1, int(time.time())), fields)
    record = sign_record(key, LOG_KIND, body)
    return Offer(
        room=record.hash,
        create=record.to_json(),
        code_entry=public_hash(code_public),
        inviter_node=a.node_id,
        inviter_identity=public_keys(a.state_dir)[0],
    )


def joiner_of(b: Install) -> Joiner:
    """B as a joiner: its node id and identity key."""
    return Joiner(b.node_id, public_keys(b.state_dir)[0])


def tries(b_link, joiner: Joiner, text: str, options: JoinOptions) -> str:
    """Join with `text`; "ok" or the PairingError reason."""
    try:
        join_with_code(b_link, joiner, text, options)
    except PairingError as error:
        return error.reason
    return "ok"


def pairing_checks(a: Install, b: Install, host: PairHost, b_link) -> list[Check]:
    """B joins by the code and then greets A at the node id the offer named."""
    code = new_code()
    expires = int(time.time()) + CODE_LIFE_S
    host.open_code(code, make_offer(a, code.public), expires, Ed25519PrivateKey.generate())
    try:
        offer = join_with_code(b_link, joiner_of(b), code.text, FOUND).offer
    except PairingError as error:
        return [(False, f"B pairs from the code alone ({error.reason}: {error.words})")]
    a_status = a.status()
    checks: list[Check] = [
        (offer.inviter_node == a.node_id, "B got A's real node id from the code"),
        (
            fingerprint(bytes.fromhex(offer.inviter_identity)) == a_status["fingerprint"],
            "the inviter identity is A's (fingerprint matches A's status)",
        ),
        (
            len(offer.room) == 64 and offer.create["kind"] == "room_log",
            "B got a room id and create",
        ),
    ]
    try:
        reply = greet(b, a, a_status)
        checks.append((reply["peer"]["fingerprint"] == a_status["fingerprint"], "B greets A"))
    except DaemonError as error:
        checks.append((False, f"B greets A at the offered node id ({error})"))
    wrong = f"{code.public}-{'0' if code.secret[0] != '0' else '1'}{code.secret[1:]}"
    checks.append(
        (tries(b_link, joiner_of(b), wrong, FOUND) == "wrong_code", "wrong secret refused")
    )
    checks.append((tries(b_link, joiner_of(b), code.text, FOUND) == "ok", "right code still works"))
    return checks


def limit_checks(
    a: Install, b: Install, host: PairHost, b_link, offset: list[float]
) -> list[Check]:
    """Three wrong tries close a code; a revoked code is gone."""
    code, revoked = new_code(), new_code()
    for each in (code, revoked):
        expires = int(time.time() + offset[0]) + CODE_LIFE_S
        host.open_code(each, make_offer(a, each.public), expires, Ed25519PrivateKey.generate())
    wrong = f"{code.public}-{'0' if code.secret[0] != '0' else '1'}{code.secret[1:]}"
    results = [tries(b_link, joiner_of(b), wrong, FOUND) for _ in range(3)]
    offset[0] += SESSION_PASS_S
    host.sweep()
    closed = [c["closed_reason"] for c in host.codes() if c["public"] == code.public]
    host.close_code(revoked.public)
    return [
        (results == ["wrong_code"] * 3, "three wrong tries each refused"),
        (bool(closed and closed[0]), "the code is closed after three unconfirmed tries"),
        (tries(b_link, joiner_of(b), code.text, GONE) == "unreachable", "closed code is gone"),
        (tries(b_link, joiner_of(b), revoked.text, GONE) == "unreachable", "revoked code is gone"),
    ]


def run(cluster: Cluster) -> list[Check]:
    """The pairing checks, with a host on A and B joining."""
    a, b = cluster["a"], cluster["b"]
    a_link, b_link = sidecar_link(a), sidecar_link(b)
    offset = [0.0]  # the host's clock runs ahead by this much, so no check sleeps a minute
    host = PairHost(lambda: a_link, lambda: time.time() + offset[0])
    pump = Pump(a_link, host)
    try:
        return pairing_checks(a, b, host, b_link) + limit_checks(a, b, host, b_link, offset)
    finally:
        pump.stop()
