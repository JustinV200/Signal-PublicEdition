"""Real installs whose entries cross: coming back after a kick, and signing beside a late entry."""

import pytest
from fakes.join_steps import confirm, index_status, new_room, pair

from signal_rooms.log import LOG_KIND, validate_entry
from signal_rooms.log.order import LogGraph
from signal_rooms.membership import sign_and_append
from signal_rooms.membership.admin import AdminDeps, AdminError, reconcile_all
from signal_rooms.membership.admin.sign.roles import reinstate
from signal_rooms.membership.join import advance_all, decline_join, join_status, make_code
from signal_rooms.membership.join.deps import JoinError
from signal_rooms.membership.join.joiner.record import load_record
from signal_rooms.signing import sign_record
from signal_rooms.store import remove_room

NO_ITEMS = {"last_aseq": None, "last_item": None}


class Crossing:
    """A room owned by A that everyone in `names` joined; C may override joins."""

    def __init__(self, cluster, names: str) -> None:
        self.cluster, self.names = cluster, names
        self.room, self.code = new_room(cluster)
        for name in names[1:]:
            pair(cluster, name, self.code)
            confirm(cluster, name, self.room)
            self.sign("a", "override", request=self.request(name))
            advance_all(cluster[name].deps)
        self.sign("a", "grant", member=cluster["c"].key, grant="approve_joins")

    def sign(self, name: str, op: str, **fields) -> str:
        """`name`'s client signs an entry, and whoever is online gets it."""
        deps, now = self.cluster[name].deps, int(self.cluster.clock.now)
        entry = sign_and_append(deps.engine, deps.identity, self.room, op, fields, now)
        self.cluster.settle()
        return entry

    def kick(self, name: str) -> str:
        return self.sign("a", "kick", member=self.cluster[name].key, **NO_ITEMS)

    def late(self, name: str, parent: str, op: str, seq: int, place: str = "", **fields) -> str:
        """An entry `name` signed on an old `parent` arrives now. `place`: "last" or "first" for
        one that sorts so among entries that are otherwise equal."""
        body = {"op": op, **fields, "room": self.room, "parent": parent, "seq": seq}
        key, now = self.cluster[name].deps.identity.identity_key, int(self.cluster.clock.now)
        tries = (
            sign_record(key, LOG_KIND, validate_entry({**body, "ts": ts}))
            for ts in range(now, now + 2000)
        )
        if place == "first":  # the lowest: what is signed next must not sort before it
            record = min(tries, key=lambda r: r.hash)
        else:
            record = next(r for r in tries if not place or r.hash > "fa")
        self.cluster["d" if "d" in self.names else "a"].engine.append_entry(
            self.room, record.to_json()
        )
        self.cluster.settle()
        return record.hash

    def view(self, name: str):
        return self.cluster[name].engine.rooms.get(self.room).view

    def sits_on(self, entry: str, other: str) -> bool:
        log = self.cluster["a"].engine.rooms.get(self.room).log
        return entry in LogGraph([log.get(h) for h in log.hashes()]).above(other)

    def request(self, name: str) -> str:
        self.cluster.settle()
        return load_record(self.cluster[name].deps.state_dir, self.room).request

    def admin(self, name: str) -> AdminDeps:
        deps = self.cluster[name].deps
        return AdminDeps(deps.identity, deps.state_dir, deps.rooms_home, deps.engine)

    def ask(self, name: str, code: str | None = None) -> str:
        """`name`, who is out, pairs and confirms again; returns the new request."""
        deps = self.cluster[name].deps
        advance_all(deps)
        reconcile_all(self.admin(name))
        if load_record(deps.state_dir, self.room).stage in ("denied", "refused"):
            decline_join(deps, self.room)
        pair(self.cluster, name, code or make_code(self.cluster["a"].deps, self.room)["code"])
        confirm(self.cluster, name, self.room)
        return self.request(name)

    def has(self, name: str) -> list[str]:
        """The installs that count `name` as a member."""
        key = self.cluster[name].key
        return [n for n in self.cluster.nodes if key in self.view(n).current().members]

    def cross_reinstate(self, name: str) -> None:
        """The owner's reinstate, signed without having seen what the others did since the kick."""
        node = self.cluster[name]
        kick = self.view("a").current().cutoffs[node.key].entry
        self.late("a", kick, "reinstate", 900, member=node.key, endpoint=node.node)


@pytest.mark.parametrize("end", ["kick", "leave"])
def test_an_override_from_before_never_undoes_a_later_kick_or_leave(join_cluster, end):
    room = Crossing(join_cluster("abc"), "abc")
    room.kick("b")
    room.sign("c", "override", request=room.ask("b"))
    room.cross_reinstate("b")
    assert room.has("b") == ["a", "b", "c"]
    if end == "kick":
        room.kick("b")
    else:
        room.sign("b", "leave", **NO_ITEMS)
    assert room.has("b") == []
    room.sign("a", "override", request=room.ask("b"))
    assert room.has("b") == ["a", "b", "c"]


@pytest.mark.parametrize("denied_first", [False, True])
def test_a_late_removal_never_costs_a_member_their_place(join_cluster, denied_first):
    """D's late entry is the head when E asks and C overrides; then a manager's removal arrives."""
    cluster = join_cluster("abcde")
    room = Crossing(cluster, "abcde")
    manager = cluster["b"].key
    room.sign("a", "promote", member=manager)
    old = room.kick("e")
    if denied_first:
        first = room.ask("e", room.code)
        room.sign("b", "deny", request=first)
    else:
        room.sign("b", "grant", member=cluster["d"].key, grant="settings")
        asked = room.ask("e", room.code)
    room.late("d", old, "device_rebind", 300, place="last", endpoint=cluster["d"].node)
    if denied_first:
        asked = room.ask("e", room.code)
        assert room.sits_on(asked, first)  # so the newer one stays the newer
    room.sign("c", "override", request=asked)
    signed = room.sign("e", "device_rebind", endpoint=cluster["e"].node)
    room.late("a", old, "kick", 901, member=manager, **NO_ITEMS)
    assert room.has("e") == list("abcde") and room.view("a").is_placed(signed)


@pytest.mark.parametrize("back", ["ask", "reinstate"])
def test_coming_back_works_while_the_head_doesnt_sit_on_the_kick(join_cluster, back):
    room = Crossing(join_cluster("abc"), "abc")
    before, node = room.view("c").head, room.cluster["b"]
    room.kick("b")
    room.late("c", before, "device_rebind", 300, place="last", endpoint=room.cluster["c"].node)
    if back == "ask":
        room.sign("a", "override", request=room.ask("b"))
    else:
        room.sign("a", "reinstate", member=node.key, endpoint=node.node)
    assert room.has("b") == ["a", "b", "c"]


def test_a_reinstate_that_crosses_a_new_request_says_so_and_keeps_the_room(join_cluster):
    room = Crossing(join_cluster("abc"), "abc")
    deps, key = room.cluster["b"].deps, room.cluster["b"].key
    room.kick("b")
    remove_room(deps.state_dir, room.room)  # as if B had cancelled while it was still syncing
    deps.engine.rooms.reload()
    pair(room.cluster, "b", make_code(room.cluster["a"].deps, room.room)["code"])
    confirm(room.cluster, "b", room.room)
    room.cluster.settle()
    with pytest.raises(AdminError, match="vote on their request"):
        reinstate(room.admin("a"), room.room, key)
    room.cross_reinstate("b")
    assert "without this request" in join_status(deps, room.room)["text"]
    assert decline_join(deps, room.room) == {"declined": "forgotten"}
    assert index_status(room.cluster, "b", room.room) == "member"


@pytest.mark.parametrize(
    ("change", "stage", "text"),
    [
        ("leave", "left", "You left this room."),
        ("kick", "removed", "You were removed from this room."),
        ("end", "ended", "This room has ended."),
        ("gone", None, "You haven't started joining this room."),
    ],
)
def test_a_joined_rooms_status_follows_the_room(join_cluster, change, stage, text):
    room = Crossing(join_cluster("abc"), "abc")
    deps = room.cluster["b"].deps
    assert join_status(deps, room.room)["stage"] == "joined"
    if change == "gone":
        remove_room(deps.state_dir, room.room)
        deps.engine.rooms.reload()
        with pytest.raises(JoinError, match=text):
            join_status(deps, room.room)
        return
    if change == "kick":
        room.kick("b")
    else:
        fields = NO_ITEMS if change == "leave" else {}
        room.sign("b" if change == "leave" else "a", change, **fields)
    status = join_status(deps, room.room)
    assert (status["stage"], status["text"]) == (stage, text)
    if change == "leave":
        room.sign("a", "override", request=room.ask("b"))
        advance_all(deps)
        assert join_status(deps, room.room)["stage"] == "joined"


NEW_DEVICE, OLD_DEVICE = "77" * 32, "66" * 32


@pytest.mark.parametrize("place", ["first", "last"])
def test_a_new_device_counts_over_an_older_own_entry_on_a_side_branch(join_cluster, place):
    """B is back in; an entry B's key signed elsewhere arrives. It is no reason to leave the kick's
    branch (`first`), except when B's new entry would lose to it there (`last`)."""
    room = Crossing(join_cluster("abc"), "abc")
    before, node = room.view("c").head, room.cluster["b"]
    kick = room.kick("b")
    room.sign("a", "override", request=room.ask("b"))
    beside = room.late(
        "c", before, "device_rebind", 300, place=place, endpoint=room.cluster["c"].node
    )
    room.late("b", beside, "device_rebind", 900, place=place, endpoint=node.node)
    new = room.sign("b", "device_rebind", endpoint=NEW_DEVICE)
    assert room.view("b").current().endpoints[node.key] == NEW_DEVICE
    if place == "first":
        log = node.engine.rooms.get(room.room).log
        assert new in LogGraph([log.get(h) for h in log.hashes()]).above(kick)


@pytest.mark.parametrize("crossed", ["an admission", "their own entry"])
def test_someone_is_let_in_although_a_side_branch_changes_the_details(join_cluster, crossed):
    """Who must approve the request, or which device its author has, differs from what the signer
    expected. Neither means that the request or the override didn't work."""
    room = Crossing(join_cluster("abcd"), "abc")
    before, node = room.view("c").head, room.cluster["c"].node
    if crossed == "an admission":
        pair(room.cluster, "d", room.code)
        confirm(room.cluster, "d", room.room)
        other = room.request("d")
        room.kick("b")
        room.late("c", other, "override", 300, place="last", request=other)
        asked = room.ask("b", room.code)  # a new code would sit on that override
    else:
        room.kick("b")
        asked = room.ask("b")
        beside = room.late("c", before, "device_rebind", 300, place="last", endpoint=node)
        room.late("b", beside, "device_rebind", 900, endpoint=OLD_DEVICE)
    room.sign("a", "override", request=asked)
    state = room.view("a").current()
    assert room.cluster["b"].key in state.members
    assert crossed == "an admission" or state.endpoints[room.cluster["b"].key] == OLD_DEVICE
