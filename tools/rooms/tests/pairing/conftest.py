"""Fixtures for the pairing tests: a fake network with a host install A and joiner installs B, C.

A's inbox is answered by a thread that feeds each `via == "pair"` item to the PairHost, like the
daemon's inbox loop will. The clock is a settable fake, so expiry needs no sleeping.
"""

import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.fake_link import FakeNetwork, Install, make_install

from signal_rooms.log import LOG_KIND, EntryHeader, make_entry_body
from signal_rooms.pairing import JoinCode, Offer, PairHost, new_code, public_hash
from signal_rooms.signing import SignedRecord, sign_record

START = 1_000_000
CODE_LIFE_S = 900


class Clock:
    """A settable clock for PairHost."""

    def __init__(self) -> None:
        self.now = float(START)

    def __call__(self) -> float:
        return self.now


@dataclass
class World:
    """Host A with an open code, joiner installs B and C, and the pieces tests poke at."""

    network: FakeNetwork
    a: Install
    b: Install
    c: Install
    host: PairHost
    clock: Clock
    signer: Ed25519PrivateKey
    record: SignedRecord
    offer: Offer
    code: JoinCode
    node_id: str
    pass_key: Ed25519PrivateKey
    stop: threading.Event = field(default_factory=threading.Event)

    def signed(self, op: str, header: EntryHeader, fields: dict[str, Any]) -> SignedRecord:
        """A log entry of `op` signed by the room owner's key."""
        return sign_record(self.signer, LOG_KIND, make_entry_body(op, header, fields))

    def wrong_text(self) -> str:
        """The open code's public part with a different secret part."""
        secret = self.code.secret
        return f"{self.code.public}-{secret[:-1]}{'0' if secret[-1] != '0' else '1'}"

    def pass_public(self) -> str:
        """The public half of the open code's pass key, as the code_create entry commits it."""
        return self.pass_key.public_key().public_bytes_raw().hex()

    def pass_session_ttl(self) -> None:
        """Let every pending session expire and sweep (an unconfirmed one counts as failed)."""
        self.clock.now += 61
        self.host.sweep()


def _serve(link: Any, host: PairHost, stop: threading.Event) -> None:
    while not stop.is_set():
        item = link.inbox_next(wait_ms=50)
        if item is not None:
            link.inbox_reply(item["id"], host.handle(item))


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    network = FakeNetwork()
    a, b, c = (make_install(network, tmp_path, name) for name in "abc")
    signer = a.identity.identity_key
    owner = a.identity.identity_public_key
    recovery = {"alg": "ed25519", "v": 1, "public_key": owner}
    fields = {"name": "Study", "mode": "full_trust", "recovery_key": recovery}
    body = make_entry_body(
        "create", EntryHeader(None, None, 1, START), {**fields, "endpoint": a.link.node_id}
    )
    record = sign_record(signer, LOG_KIND, body)
    code = new_code()
    offer = Offer(
        room=record.hash,
        create=record.to_json(),
        code_entry=public_hash(code.public),
        inviter_node=a.link.node_id,
        inviter_identity=owner,
    )
    clock = Clock()
    host = PairHost(lambda: a.link, clock)
    pass_key = Ed25519PrivateKey.generate()
    node_id = host.open_code(code, offer, START + CODE_LIFE_S, pass_key)
    built = World(network, a, b, c, host, clock, signer, record, offer, code, node_id, pass_key)
    thread = threading.Thread(target=_serve, args=(a.link, host, built.stop), daemon=True)
    thread.start()
    yield built
    built.stop.set()
    thread.join(2)
