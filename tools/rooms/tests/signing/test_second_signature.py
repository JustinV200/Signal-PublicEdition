"""One body, one record: a second valid signature over a held record changes nothing.

A bad signature is still refused, and never stands in the way of a good copy with the same hash.
"""

import base64
import json
from functools import partial

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes import ed_nonce
from fakes.content_room import ContentRoom
from fakes.sync_room import RoomLog, new_signer

from signal_rooms.content import ContentStore
from signal_rooms.content.store import ContentStoreError
from signal_rooms.log import LogStore
from signal_rooms.log.store import LogStoreError
from signal_rooms.signing import signing_bytes, verify_record


def _twin(key: Ed25519PrivateKey, record: dict) -> dict:
    """The same record under another valid signature by the same key."""
    signature = ed_nonce.sign(key, signing_bytes(record["kind"], record["body"]))
    return {**record, "sig": base64.b64encode(signature).decode()}


def _forged(record: dict) -> dict:
    """The same record under a signature that doesn't verify."""
    return {**record, "sig": base64.b64encode(bytes(64)).decode()}


def test_second_signature_is_the_same_log_entry(tmp_path):
    owner = new_signer(1)
    first = RoomLog(owner).records()[0]
    second = _twin(owner.key, first)
    room_id = verify_record(first, "room_log").hash
    assert second["sig"] != first["sig"]
    assert verify_record(second, "room_log").hash == room_id

    path = tmp_path / f"{room_id}.json"
    store = LogStore(tmp_path, room_id, partial(verify_record, kind="room_log"))
    with pytest.raises(LogStoreError):
        store.add(_forged(first))  # a bad copy that comes first doesn't take the good one's place
    assert (store.add(first), store.add(second)) == ("added", "duplicate")
    with pytest.raises(LogStoreError):
        store.add(_forged(first))  # and holding a good copy doesn't let a bad one in
    assert json.loads(path.read_text(encoding="utf-8"))["sig"] == first["sig"]

    # Another install may hold the other signature: its file loads under the same name.
    path.write_text(json.dumps(second), encoding="utf-8")
    other = LogStore(tmp_path, room_id, partial(verify_record, kind="room_log"))
    assert other.load() == [] and other.get(room_id).sig == second["sig"]


def test_second_signature_is_the_same_item(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    item = room.item(room.a, 1, None)
    first, fields = item.to_json(), room.fields[item.hash]
    second = _twin(room.a, first)
    stub, full = {"record": first}, {"record": second, "fields": fields}

    path = tmp_path / f"{item.hash}.json"
    store = ContentStore(tmp_path, room.room)
    with pytest.raises(ContentStoreError):
        store.add({"record": _forged(first)})
    # The second copy brings the fields: they are kept, under the signature held first.
    assert (store.add(stub), store.add(full), store.add(full)) == ("added", *["duplicate"] * 2)
    with pytest.raises(ContentStoreError):
        store.add({"record": _forged(first), "fields": fields})
    disk = json.loads(path.read_text(encoding="utf-8"))
    assert disk == {"record": first, "fields": fields}

    assert store.index.hashes_at(item.author, 1) == (item.hash,)  # one item, not a fork

    # A bad file that `load` skipped isn't held: a good stub replaces it and survives a restart.
    path.write_text(json.dumps({"record": _forged(first)}), encoding="utf-8")
    restarted = ContentStore(tmp_path, room.room)
    assert len(restarted.load()) == 1
    assert restarted.add(stub) == "added"
    again = ContentStore(tmp_path, room.room)
    assert again.load() == [] and again.get(item.hash) is not None
