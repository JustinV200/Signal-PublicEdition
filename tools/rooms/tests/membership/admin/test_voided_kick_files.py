"""A kick that a rotate voids: files deleted while we were out aren't posted as deletes. A kick
voided before the files worker saw us out interrupted nothing, so those deletes are posted."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fakes.files_room import FakeClock

from signal_rooms.daemon.workers.files import make
from signal_rooms.files import FILE_VERSION
from signal_rooms.files.brake.judge import SETTLE_S
from signal_rooms.membership.admin import (
    RotateRequest,
    kick,
    log_page,
    reconcile_all,
    rotate_owner_key,
)


def _worker(node):
    """The files worker over one cluster install."""
    components = {"sync": node.engine, "room_content": node.engine.content}
    context = SimpleNamespace(state_dir=node.install.state_dir, components=components)
    context.add_component = lambda name, value: components.update({name: value})
    return make(context)


@pytest.mark.parametrize("worker_saw_the_kick", [True, False])
def test_deletes_around_a_voided_kick(make_cluster, deps, worker_saw_the_kick):
    cluster = make_cluster("abc")
    cluster.settle()
    a, c = deps(cluster, "a"), cluster["c"]
    note = Path(c.room.folder) / "a.txt"
    note.write_bytes(b"x")
    worker = _worker(c)
    clock = FakeClock()
    worker.for_room(cluster.room_id).brake.clock = clock
    worker.tick_all()
    assert len(c.engine.content.accepted(cluster.room_id, FILE_VERSION)) == 1
    cluster.settle()  # A has the file before it kicks
    kicked = kick(a, cluster.room_id, c.signer.pub)["entry"]
    cluster.settle()
    reconcile_all(deps(cluster, "c"))
    note.unlink()
    if worker_saw_the_kick:
        worker.tick_all()
        assert worker._syncs[cluster.room_id].state.items() == []
    parent = next(r["parent"] for r in log_page(a, cluster.room_id)["rows"] if r["hash"] == kicked)
    new_key = Ed25519PrivateKey.generate().public_key()
    new = new_key.public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    rotate_owner_key(a, cluster.room_id, RotateRequest(cluster.log.recovery_code, new, parent))
    cluster.settle(4)
    reconcile_all(deps(cluster, "c"))
    assert c.engine.content.can_post(cluster.room_id, FILE_VERSION)
    worker.tick_all()
    clock.now += SETTLE_S  # a delete waits out the brake's quiet time
    worker.tick_all()
    posted = 1 if worker_saw_the_kick else 2  # the second is the tombstone
    assert len(c.engine.content.accepted(cluster.room_id, FILE_VERSION)) == posted
