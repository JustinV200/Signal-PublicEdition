"""Ownership changes: the new owner commits a fresh recovery key; its code is kept until saved."""

import pytest

from signal_rooms.log.rules import is_owner
from signal_rooms.membership.admin import (
    AdminError,
    commit_if_new_owner,
    forget_code,
    reconcile_all,
    recovery_code,
    room_view,
    sign_entry,
    transfer,
    waiting_code,
)
from signal_rooms.membership.recovery_file import code_path
from signal_rooms.sync import ROOM_NOT_READY


def test_code_stays_until_saved(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    b = cluster["b"].signer.pub
    transfer(deps(cluster, "a"), cluster.room_id, b, False, cluster.log.recovery_code)
    cluster.settle()
    assert is_owner(cluster["b"].room.view.current(), b)
    reconcile_all(deps(cluster, "b"))
    cluster.settle()
    shown = waiting_code(deps(cluster, "b"), cluster.room_id)
    assert shown["code"] and waiting_code(deps(cluster, "b"), cluster.room_id) == shown
    forget_code(deps(cluster, "b"), cluster.room_id, shown["key"])
    forget_code(deps(cluster, "b"), cluster.room_id, shown["key"])  # repeating it is fine
    assert waiting_code(deps(cluster, "b"), cluster.room_id) == {"code": None, "key": None}
    with pytest.raises(AdminError, match=ROOM_NOT_READY):  # not open here: not "nothing to save"
        waiting_code(deps(cluster, "b"), "ab" * 32)
    assert not any(cluster[n].room.view.current().recovery_pending for n in "abc")


def test_refused_commit_waits_for_a_new_entry(make_cluster, deps, monkeypatch):
    cluster = make_cluster("abc")
    cluster.settle()
    a, b, c = (deps(cluster, name) for name in "abc")
    room = cluster["b"].room
    transfer(a, cluster.room_id, cluster["b"].signer.pub, False, cluster.log.recovery_code)
    cluster.settle()

    def refuse(*args, **kwargs):
        raise AdminError("no")

    with monkeypatch.context() as patch:
        patch.setattr(recovery_code, "sign", refuse)
        with pytest.raises(AdminError):
            commit_if_new_owner(b, room)
    assert commit_if_new_owner(b, room) is False  # same log, so not even tried
    sign_entry(c, cluster.room_id, "device_rebind", {"endpoint": cluster["c"].signer.node})
    cluster.settle()
    assert commit_if_new_owner(b, room) is True


@pytest.mark.parametrize("stored", [True, False])
def test_an_error_around_the_commit_never_gives_a_wrong_code(
    make_cluster, deps, monkeypatch, stored
):
    """Stored, then reading the room again fails: the sealed code is the commit's only copy. Not
    stored (a full disk): that code is never shown, only the one the next commit brings."""
    cluster = make_cluster("abc")
    cluster.settle()
    b, room = deps(cluster, "b"), cluster["b"].room
    transfer(deps(cluster, "a"), room.room_id, b.identity.identity_public_key, False,
             cluster.log.recovery_code)  # fmt: skip
    cluster.settle()
    real = type(room).refresh

    def failing(self, *args):
        if stored:
            real(self)
        raise PermissionError("in use")

    owner, name = (type(room), "refresh") if stored else (type(room.log), "add")
    with monkeypatch.context() as patch:
        patch.setattr(owner, name, failing)
        with pytest.raises(PermissionError):
            commit_if_new_owner(b, room)
    assert room.view.current().recovery_pending is not stored
    assert room_view(b, room.room_id, {})["recovery_code_waiting"] is stored
    if not stored:
        assert waiting_code(b, room.room_id)["code"] is None
        assert commit_if_new_owner(b, room) is True
    assert waiting_code(b, room.room_id)["code"]


def test_unreadable_recovery_code_is_kept(make_cluster, deps):
    cluster = make_cluster("abc")
    cluster.settle()
    transfer(
        deps(cluster, "a"),
        cluster.room_id,
        cluster["b"].signer.pub,
        False,
        cluster.log.recovery_code,
    )
    cluster.settle()
    reconcile_all(deps(cluster, "b"))
    cluster.settle()
    key = cluster["b"].room.view.current().recovery_key["public_key"]
    path = code_path(cluster["b"].install.state_dir, cluster.room_id, key)
    path.write_text("not json")
    with pytest.raises(AdminError, match="Couldn't open the saved recovery code"):
        waiting_code(deps(cluster, "b"), cluster.room_id)
    assert path.exists()
