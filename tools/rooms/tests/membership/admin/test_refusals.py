"""Every refusal an admin action can give, in words, with nothing added to the log."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest

from signal_rooms.identity import fingerprint
from signal_rooms.log.recovery import new_recovery
from signal_rooms.membership import entry_parent
from signal_rooms.membership.admin import (
    LOST_CODE_TEXT,
    AdminError,
    RotateRequest,
    change_mode,
    change_setting,
    demote,
    end_room,
    kick,
    leave_room,
    preview,
    promote,
    reinstate,
    rotate_owner_key,
    step_down,
    transfer,
)
from signal_rooms.membership.admin.sign.roles import NO_DEVICE_TEXT
from signal_rooms.membership.admin.sign.room import PAYER_RUNS_ON_TEXT
from signal_rooms.membership.admin.sign.rotate import BEFORE_YOU_TEXT
from signal_rooms.membership.entry_judge import Change
from signal_rooms.sync.rooms import FOLDER_MISSING, RoomSet

WRONG_CODE = new_recovery().code
PAYER = {"runs_on": "member", "include": [], "exclude": []}


def _refused_preview(deps, room_id: str, op: str, fields: dict) -> None:
    """A preview that says no, raised as the action would."""
    shown = preview(deps, room_id, op, fields)
    if shown["allowed"] is False:
        raise AdminError(shown["reason"])


# row -> (installs, managers promoted first, who acts, action(deps, room, keys, owner code), words)
ROWS = {
    "plain member kicks": (
        "abc", "", "b", lambda d, r, k, c: kick(d, r, k["c"]), "only the owner or a manager",
    ),
    "manager kicks manager": (
        "abc", "bc", "b", lambda d, r, k, c: kick(d, r, k["c"]), "a manager can only kick plain",
    ),
    "manager promotes": (
        "abc", "b", "b", lambda d, r, k, c: promote(d, r, k["c"]), "only the owner can promote",
    ),
    "manager demotes owner": (
        "abc", "b", "b", lambda d, r, k, c: demote(d, r, k["a"]), "only the owner can demote",
    ),
    "plain member sets a setting": (
        "abc", "", "b", lambda d, r, k, c: change_setting(d, r, "name", "X"), "change settings",
    ),
    "transfer without code": (
        "abc", "", "a", lambda d, r, k, c: transfer(d, r, k["b"], False, None), LOST_CODE_TEXT,
    ),
    "transfer with a wrong code": (
        "abc", "", "a", lambda d, r, k, c: transfer(d, r, k["b"], False, WRONG_CODE),
        "isn't this room's current recovery code",
    ),
    "step down with no one to take over": (
        "a", "", "a", lambda d, r, k, c: step_down(d, r, False, c), "no one to take over",
    ),
    "reinstate with no kicked device": (
        "abc", "", "a", lambda d, r, k, c: reinstate(d, r, k["c"]), NO_DEVICE_TEXT,
    ),
    "payer runs on a plain member": (
        "abc", "", "a",
        lambda d, r, k, c: change_setting(d, r, "payer", {**PAYER, "member": k["b"]}),
        PAYER_RUNS_ON_TEXT,
    ),
    "manager changes the mode": (
        "abc", "b", "b", lambda d, r, k, c: change_mode(d, r, "chat_only"),
        "only the owner can change",
    ),
    "rotate onto a member": (
        "abc", "", "a", lambda d, r, k, c: rotate_owner_key(d, r, RotateRequest(c, k["b"], r)),
        BEFORE_YOU_TEXT,
    ),
    "preview a rotate to a key that isn't one": (
        "abc", "", "a",
        lambda d, r, k, c: _refused_preview(
            d, r, "rotate_owner_key", {"parent": r, "new_key": "ab" * 32}
        ),
        "That isn't a usable owner key",
    ),
    "rotate with a wrong code": (
        "abc", "", "a",
        lambda d, r, k, c: rotate_owner_key(d, r, RotateRequest(WRONG_CODE, "cd" * 32, r)),
        "isn't this room's current recovery code",
    ),
}  # fmt: skip


@pytest.mark.parametrize("row", ROWS)
def test_admin_refusals(make_cluster, deps, row):
    names, managers, actor, action, words = ROWS[row]
    cluster = make_cluster(names)
    cluster.settle()
    for name in managers:
        promote(deps(cluster, "a"), cluster.room_id, cluster[name].signer.pub)
    cluster.settle()
    keys = {name: cluster[name].signer.pub for name in names}
    before = len(cluster[actor].room.log.hashes())
    with pytest.raises(AdminError) as refusal:
        action(deps(cluster, actor), cluster.room_id, keys, cluster.log.recovery_code)
    assert words in str(refusal.value)
    assert len(cluster[actor].room.log.hashes()) == before


def test_preview_fills_in_what_the_action_does(make_cluster, deps):
    """Leave needs a cut-off and reinstate a device; the owner's leave waits for the code."""
    cluster = make_cluster("abc")
    cluster.settle()
    a, b, c = deps(cluster, "a"), deps(cluster, "b"), cluster["c"].signer.pub
    room = cluster.room_id
    assert preview(b, room, "leave", {})["allowed"] is True
    assert preview(a, room, "leave", {})["allowed"] is None
    unkicked = preview(a, room, "reinstate", {"member": c})
    assert (unkicked["allowed"], unkicked["reason"]) == (False, NO_DEVICE_TEXT)
    for op, field in (("kick", "member"), ("transfer", "to")):
        shown = preview(a, room, op, {field: c}, {c: "Sam"})
        assert shown["fingerprint"] == fingerprint(bytes.fromhex(c))
    kick(a, room, c)
    assert preview(a, room, "reinstate", {"member": c})["allowed"] is True


@pytest.mark.parametrize(
    ("clean_on", "trials"),  # which trial of each stand-in is clean, and how many are run in all
    [((None, None, None), 24), ((3, 3, 3), 9), ((1, None, None), 17)],
)
def test_a_hostile_log_cannot_make_a_preview_hold_up_the_room(
    make_cluster, deps, monkeypatch, clean_on, trials
):
    """However bad every parent looks, each stand-in takes at most eight trials, all without the
    room's lock (the inbox of every room waits for it). The preview warns if any stand-in finds no
    clean parent, even when the first one did, and only then."""
    cluster = make_cluster("abc")
    cluster.settle()
    a, room = deps(cluster, "a"), cluster["a"].room
    for name in "uvwxyz":
        change_setting(a, room.room_id, "name", name)
    real, was_free, tried = entry_parent._try, [], Counter()

    def lock_is_free() -> bool:
        return room.lock.acquire(blocking=False) and not room.lock.release()

    def mostly_unclean(room, record, rules):
        with ThreadPoolExecutor(1) as other_thread:
            was_free.append(other_thread.submit(lock_is_free).result())
        trial, stand_in = real(room, record, rules), record.body["recovery_sig"]["sig"]
        tried[stand_in] += 1
        if tried[stand_in] == clean_on[list(tried).index(stand_in)]:
            return replace(trial, placement=replace(trial.placement, changes=()))
        changes = (Change(("order",), None, None),)
        return replace(
            trial, placement=replace(trial.placement, changes=changes), lost=(("mode",),)
        )

    monkeypatch.setattr(entry_parent, "_try", mostly_unclean)
    shown = preview(a, room.room_id, "transfer", {"to": cluster["b"].signer.pub})
    warned = any("takes over" in line for line in shown["lines"])
    assert shown["allowed"] is None and warned is (None in clean_on)
    assert was_free == [True] * trials


@pytest.mark.parametrize(
    ("op", "field"),
    [("kick", "member"), ("mode_change", "mode"), ("rotate_owner_key", "last_item")],
)
def test_preview_refuses_a_field_that_is_not_text(make_cluster, deps, op, field):
    cluster = make_cluster("a")
    with pytest.raises(AdminError, match="must be text"):
        preview(deps(cluster, "a"), cluster.room_id, op, {"parent": cluster.log.head, field: ["x"]})


def test_leave_and_end_say_when_the_folder_is_missing(make_cluster, deps):
    cluster = make_cluster("ab")
    cluster.settle()
    node, room, admin = cluster["a"], cluster.room_id, deps(cluster, "a")
    folder = Path(node.room.folder)
    folder.rename(folder.with_name("moved"))
    node.engine.rooms = RoomSet(node.install.state_dir, node.signer.pub)  # the next start
    node.engine.rooms.reload()
    for action in (lambda: leave_room(admin, room, False), lambda: end_room(admin, room)):
        with pytest.raises(AdminError) as refusal:
            action()
        assert str(refusal.value) == FOLDER_MISSING
    assert not folder.exists()


@pytest.mark.parametrize(
    ("op", "fields"), [("promote", {}), ("setting", {}), ("approve", {"request": ["x"]})]
)
def test_preview_says_what_is_wrong_with_the_fields(make_cluster, deps, op, fields):
    cluster = make_cluster("a")
    shown = preview(deps(cluster, "a"), cluster.room_id, op, fields)
    assert shown["allowed"] is False and shown["reason"].startswith(f"{op} entry: ")
