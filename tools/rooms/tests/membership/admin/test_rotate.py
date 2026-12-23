"""Rotating the owner key with the recovery code voids a kick and previews what it undoes."""

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fakes.sync_room import new_signer, signed_entry

from signal_rooms.identity import fingerprint
from signal_rooms.log.recovery import derive_recovery_key, recovery_commit
from signal_rooms.membership.admin import (
    AdminError,
    RotateRequest,
    change_setting,
    kick,
    leave_room,
    log_page,
    preview,
    promote,
    reconcile_all,
    reinstate,
    rotate_owner_key,
    set_grant,
    transfer,
    waiting_code,
)
from signal_rooms.membership.admin.change_words import change_lines
from signal_rooms.membership.admin.sign.rotate import (
    OLD_PARENT_TEXT,
    PENDING_TEXT,
    PICK_ENTRY_TEXT,
)
from signal_rooms.membership.entry_judge import Change
from signal_rooms.store import get_room


def _fresh_key() -> str:
    return (
        Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    )


def _kick_parent(deps, room_id: str, entry: str) -> str:
    """The parent of the kick entry `entry` (the last entry the owner trusts)."""
    return next(r["parent"] for r in log_page(deps, room_id)["rows"] if r["hash"] == entry)


def test_rotate_voids_kick_and_member_resumes(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    a, c = deps(cluster, "a"), cluster["c"]
    kicked = kick(a, cluster.room_id, c.signer.pub)["entry"]
    cluster.settle()
    item = cluster.post("b", "while C is kicked")
    cluster.settle()
    assert cluster.has("c", [item])["accepted"] == []
    request = RotateRequest(
        cluster.log.recovery_code, _fresh_key(), _kick_parent(a, cluster.room_id, kicked)
    )
    result = rotate_owner_key(a, cluster.room_id, request)
    assert result["recovery_code"] and result["recovery_code"] != cluster.log.recovery_code
    assert waiting_code(a, cluster.room_id)["key"] == result["recovery_key"]
    cluster.settle(4)
    assert c.room.own_status() == "member"
    reconcile_all(deps(cluster, "c"))
    assert get_room(c.install.state_dir, cluster.room_id).status == "member"
    assert cluster.has("c", [item])["accepted"] == [item]  # C re-fetched what it missed
    reconcile_all(a)
    assert get_room(cluster["a"].install.state_dir, cluster.room_id).status == "removed"


def test_preview_lists_what_rotate_voids(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    a = deps(cluster, "a")
    kicked = kick(a, cluster.room_id, cluster["c"].signer.pub)["entry"]
    before = len(cluster["a"].room.log.hashes())
    fields = {"parent": _kick_parent(a, cluster.room_id, kicked), "new_key": _fresh_key()}
    shown = preview(a, cluster.room_id, "rotate_owner_key", fields)
    assert [row["hash"] for row in shown["voids"]] == [kicked]
    assert shown["needs_dialog"] is True and shown["allowed"] is None
    assert len(cluster["a"].room.log.hashes()) == before  # nothing was signed
    first = cluster.post("a", "one")
    cluster.post("a", "two")
    keep_first = preview(a, cluster.room_id, "rotate_owner_key", {**fields, "last_item": first})
    assert any("1 items by the old key" in line for line in keep_first["lines"])


def test_preview_lists_what_falls_with_the_voided_entries(make_cluster, deps):
    """B is a manager only by a promotion the rotate voids, so B's own changes fall too."""
    cluster = make_cluster("abc")
    cluster.settle()
    room, a, b = cluster.room_id, deps(cluster, "a"), deps(cluster, "b")
    parent = cluster["a"].room.view.head
    promoted = promote(a, room, cluster["b"].signer.pub)["entry"]
    cluster.settle()
    kicked = kick(b, room, cluster["c"].signer.pub)["entry"]
    cluster.settle()
    shown = preview(a, room, "rotate_owner_key", {"parent": parent}, {})
    assert [(v["hash"], v["depends"]) for v in shown["voids"]] == [
        (promoted, False),
        (kicked, True),
    ]
    back = f"{fingerprint(bytes.fromhex(cluster['c'].signer.pub))} is back in the room"
    assert any(back in line for line in shown["lines"])
    request = RotateRequest(cluster.log.recovery_code, _fresh_key(), parent)
    done = rotate_owner_key(a, room, request)
    assert [line for line in shown["lines"] if line in done["also"]] == done["also"] != []
    assert not any(cluster["a"].room.view.is_placed(h) for h in (promoted, kicked))


def test_many_small_changes_never_hide_a_person(make_cluster, deps):
    """A rotate undoes 24 grants and a kick: the long list is cut, but C's return isn't."""
    people = [new_signer(100 + i) for i in range(8)]

    def join_all(log, signers):
        inside = list(signers.values())
        for person in people:
            log.join(person, inside)
            inside.append(person)

    cluster = make_cluster("abc", prepare=join_all)
    room, a, c = cluster.room_id, deps(cluster, "a"), cluster["c"].signer.pub
    parent = cluster["a"].room.view.head
    for person in people:
        for grant in ("invite", "approve_joins", "settings"):
            set_grant(a, room, person.pub, grant, True)
    kick(a, room, c)
    shown = preview(a, room, "rotate_owner_key", {"parent": parent})["lines"]
    request = RotateRequest(cluster.log.recovery_code, _fresh_key(), parent)
    also = rotate_owner_key(a, room, request)["also"]
    back = f"{fingerprint(bytes.fromhex(c))} is back in the room"
    for lines in (shown, also):
        assert any(back in line for line in lines)
        assert any(line.startswith("And ") for line in lines)


def test_changes_about_people_are_never_cut():
    people = [Change(("member", f"{i:02x}" * 32), None, True) for i in range(25)]
    small = [Change(("mode",), "secure", "chat_only"), Change(("setting", "name"), "A", "B")]
    lines = change_lines([*small, *people], {})
    assert [("is back in the room" in line) for line in lines] == [True] * 25 + [False]
    assert lines[-1] == "And 2 more changes."


def test_preview_finds_a_parent_past_the_row_cap(make_cluster, deps, monkeypatch):
    monkeypatch.setattr("signal_rooms.membership.admin.read.rotate_preview.MAX_LIMIT", 2)
    cluster = make_cluster("ab")
    a, parent = deps(cluster, "a"), cluster["a"].room.view.head
    made = [change_setting(a, cluster.room_id, "name", f"n{i}")["entry"] for i in range(4)]
    shown = preview(a, cluster.room_id, "rotate_owner_key", {"parent": parent})
    assert [row["hash"] for row in shown["voids"]] == made[-2:]
    assert shown["lines"][0].startswith("4 entries")


def test_a_crash_after_the_rotate_keeps_the_new_code(make_cluster, deps, monkeypatch):
    cluster = make_cluster("ab")
    a, room = deps(cluster, "a"), cluster["a"].room
    parent, real = room.view.head, type(room).refresh

    def failing(self, *args):
        real(self)
        raise PermissionError("in use")

    request = RotateRequest(cluster.log.recovery_code, _fresh_key(), parent)
    with monkeypatch.context() as patch:
        patch.setattr(type(room), "refresh", failing)
        with pytest.raises(PermissionError):
            rotate_owner_key(a, cluster.room_id, request)
    code = waiting_code(a, cluster.room_id)["code"]
    key = room.view.current().recovery_key
    assert recovery_commit(derive_recovery_key(code)) == key


def test_rotate_refuses_a_parent_that_hadnt_seen_the_owner_change(make_cluster, deps):
    """A later entry could re-order the two and drop the rotate, its code spent."""
    cluster = make_cluster("abc")
    cluster.settle()
    a, base = deps(cluster, "a"), cluster.log.head
    transfer(a, cluster.room_id, cluster["b"].signer.pub, False, cluster.log.recovery_code)
    cluster.settle()
    reconcile_all(deps(cluster, "b"))
    cluster.settle()
    record, _ = signed_entry(cluster["c"].signer, cluster.log, base, 60, "device_rebind",
                             endpoint="cd" * 32)  # fmt: skip
    b = deps(cluster, "b")
    late = b.engine.append_entry(cluster.room_id, record)
    code = waiting_code(b, cluster.room_id)["code"]
    with pytest.raises(AdminError, match=OLD_PARENT_TEXT):
        rotate_owner_key(b, cluster.room_id, RotateRequest(code, _fresh_key(), late))


def test_rotate_waits_until_we_have_joined(make_cluster, deps):
    # A joiner holds none of the old key's items yet, so its rotate would void them all.
    cluster = make_cluster("ab")
    room, a = cluster["a"].room, deps(cluster, "a")
    room.index_status = "pending"
    request = RotateRequest(cluster.log.recovery_code, _fresh_key(), room.view.head)
    assert cluster.log.recovery_code not in repr(request)
    with pytest.raises(AdminError, match=PENDING_TEXT):
        rotate_owner_key(a, cluster.room_id, request)
    with pytest.raises(AdminError, match=PENDING_TEXT):
        preview(a, cluster.room_id, "rotate_owner_key", {"parent": room.view.head})


def test_rotate_refuses_parent_before_the_recovery_commit(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    moved = transfer(
        deps(cluster, "a"),
        cluster.room_id,
        cluster["b"].signer.pub,
        False,
        cluster.log.recovery_code,
    )["entry"]
    cluster.settle()
    reconcile_all(deps(cluster, "b"))
    cluster.settle()
    b = deps(cluster, "b")
    code = waiting_code(b, cluster.room_id)[
        "code"
    ]  # B commits its own recovery key; the epoch stays put
    before = len(cluster["b"].room.log.hashes())
    with pytest.raises(AdminError):
        rotate_owner_key(b, cluster.room_id, RotateRequest(code, _fresh_key(), moved))
    assert len(cluster["b"].room.log.hashes()) == before


def test_rotate_refuses_a_key_with_history(make_cluster, deps):
    # C left after a kick and a reinstate: not a member or kicked now, but it was in the room.
    cluster = make_cluster("abc")
    cluster.settle()
    a, c = deps(cluster, "a"), cluster["c"].signer.pub
    parent = kick(a, cluster.room_id, c)["entry"]
    cluster.settle()
    reinstate(a, cluster.room_id, c)
    cluster.settle()
    reconcile_all(deps(cluster, "c"))
    leave_room(deps(cluster, "c"), cluster.room_id, False)
    cluster.settle()
    before = len(cluster["a"].room.log.hashes())
    request = RotateRequest(cluster.log.recovery_code, c, parent)
    with pytest.raises(AdminError):
        rotate_owner_key(a, cluster.room_id, request)
    assert len(cluster["a"].room.log.hashes()) == before


@pytest.mark.parametrize(
    ("trusted", "words"),
    [("dropped override", PICK_ENTRY_TEXT), ("placed child", "new key was kicked")],
)
def test_rotate_the_log_would_drop_keeps_the_code_unspent(make_cluster, deps, trusted, words):
    # A deny beat a concurrent override today. A rotate on the override's branch makes the
    # override win, and the kick on it, so the newcomer is kicked by the time the rotate is judged.
    newcomer, request = new_signer(77), {}

    def ask_to_join(log, signers):
        log.add(signers["a"], "promote", member=signers["b"].pub)
        request["hash"] = log.add(newcomer, "join_request", **log.request_fields(newcomer))

    cluster = make_cluster("abc", mode="secure", prepare=ask_to_join)
    a, base = deps(cluster, "a"), cluster.log.head

    def append(name: str, parent: str, op: str, **fields) -> str:
        record, _ = signed_entry(cluster[name].signer, cluster.log, parent, 60, op, **fields)
        return a.engine.append_entry(cluster.room_id, record)

    override = append("b", base, "override", request=request["hash"])
    out = append("b", override, "kick", member=newcomer.pub, last_aseq=None, last_item=None)
    append("a", base, "deny", request=request["hash"])
    child = append("c", out, "device_rebind", endpoint="cd" * 32)
    states = {row["hash"]: row["state"] for row in log_page(a, cluster.room_id)["rows"]}
    assert (states[override], states[child]) == ("dropped", "placed")

    before = cluster["a"].room.log.hashes()
    parent = override if trusted == "dropped override" else child
    code = cluster.log.recovery_code
    with pytest.raises(AdminError, match=words):
        rotate_owner_key(a, cluster.room_id, RotateRequest(code, newcomer.pub, parent))
    assert cluster["a"].room.log.hashes() == before
    new_key = _fresh_key()
    rotate_owner_key(a, cluster.room_id, RotateRequest(code, new_key, base))
    assert cluster["a"].room.view.current().owner == new_key
