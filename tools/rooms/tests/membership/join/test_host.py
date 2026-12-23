"""Creating a room and making, revoking, closing and expiring join codes."""

from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.daemon.api.routes import join as join_routes
from signal_rooms.daemon.api.routes import join_host
from signal_rooms.log import LogStore
from signal_rooms.log.recovery import derive_recovery_key, recovery_commit
from signal_rooms.membership.admin import AdminDeps, promote, waiting_code
from signal_rooms.membership.join import (
    close_dead_codes,
    create_room,
    list_codes,
    make_code,
    revoke_code,
    revoke_expired_codes,
)
from signal_rooms.store import get_room


def test_create_room_writes_log_index_and_shows_code_once(join_cluster):
    node = join_cluster("a")["a"]
    created = create_room(node.deps, "Study group", "secure")
    entry = get_room(node.install.state_dir, created.room)
    assert entry.status == "member" and entry.name == "Study group"
    room = node.engine.rooms.get(created.room)
    create = room.log.get(created.room).body
    assert create["owner_name"] == "a" and create["mode"] == "secure"
    assert create["recovery_key"] == recovery_commit(derive_recovery_key(created.recovery_code))
    # The recovery code is in no file we wrote (state, rooms home) and not in the repr.
    secret = created.recovery_code.replace("-", "")
    assert secret not in repr(created)
    for root in (node.install.state_dir, node.deps.rooms_home):
        for path in root.rglob("*"):
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="ignore")
                assert secret not in text.replace("-", "")


def test_create_seals_the_code_first(join_cluster, monkeypatch):
    """Sealed before the create entry is stored; the reply keeps the shape the console reads."""
    node = join_cluster("a")["a"]
    real, sealed_before = LogStore.add, []

    def add(store, raw):
        sealed_before.extend(node.install.state_dir.rglob("recovery-codes/*.json"))
        return real(store, raw)

    monkeypatch.setattr(LogStore, "add", add)
    monkeypatch.setattr(join_routes, "join_deps", lambda context: node.deps)
    [route] = [r for r in join_host.ROUTES if r.path == "/join/create"]
    reply = route.handler(None, {"name": "Study group", "mode": "secure"})
    shown = {"code": reply["recovery_code"], "key": reply["recovery_key"]}
    assert set(reply) == {
        "room",
        "name",
        "folder",
        "mode",
        "shown_once",
        "recovery_code",
        "recovery_key",
    }
    assert len(sealed_before) == 1
    admin = AdminDeps(node.install.identity, node.install.state_dir, node.deps.rooms_home,
                      node.engine)  # fmt: skip
    assert waiting_code(admin, reply["room"]) == shown


def test_code_create_open_and_revoke(join_cluster):
    cluster = join_cluster("a")
    node = cluster["a"]
    room, code = new_room(cluster)
    [row] = list_codes(node.deps, room)
    assert row["open_here"] and row["public"] == code.replace("-", "")[:5]
    assert 0 < row["seconds_left"] <= 86400 and row["author"]["key"] == node.key
    entry = node.engine.rooms.get(room).view.current().codes[row["code_entry"]]
    assert entry.pass_key and not entry.revoked
    assert revoke_code(node.deps, room, row["code_entry"])["closed_here"] is True
    assert list_codes(node.deps, room) == [] and node.host.codes() == []


def test_dead_codes_close(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    cluster.settle()
    admin = AdminDeps(
        cluster["a"].install.identity, cluster["a"].install.state_dir,
        cluster["a"].deps.rooms_home, cluster["a"].engine,
    )  # fmt: skip
    promote(admin, room, cluster["b"].key)  # a manager may make codes
    cluster.settle()
    make_code(cluster["b"].deps, room)
    cluster.settle()
    code_entry = cluster["b"].host.codes()[0]["code_entry"]
    revoke_code(cluster["a"].deps, room, code_entry)  # the owner revokes B's code
    cluster.settle()
    assert len(close_dead_codes(cluster["b"].deps)) == 1
    assert close_dead_codes(cluster["b"].deps) == []


def test_expired_code_is_revoked_in_the_log(join_cluster):
    cluster = join_cluster("a")
    node = cluster["a"]
    room, _ = new_room(cluster)
    assert revoke_expired_codes(node.deps) == []  # still live
    cluster.clock.now += 86400 + 5
    [entry] = revoke_expired_codes(node.deps)
    state = node.engine.rooms.get(room).view.current()
    assert all(code.revoked for code in state.codes.values()) and entry
    assert revoke_expired_codes(node.deps) == []  # once only
