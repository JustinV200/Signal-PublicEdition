"""Joining by code end to end over the fake network: votes, override, re-confirm, revoked code."""

from pathlib import Path

import pytest
from fakes.join_steps import approve, confirm, index_status, new_room, pair, stage

from signal_rooms.membership.entry_signer import sign_and_append
from signal_rooms.membership.join import (
    advance,
    decline_join,
    join_status,
    revoke_code,
)
from signal_rooms.membership.join.deps import JoinError
from signal_rooms.membership.join.joiner import progress as progress_module
from signal_rooms.membership.join.joiner.record import load_record
from signal_rooms.pairing.host import PAIRED_TTL_S
from signal_rooms.store import get_room, update_room
from signal_rooms.sync.rooms import FOLDER_MISSING, RoomSet


def test_code_join_pending_until_unanimous(join_cluster):
    cluster = join_cluster("abc")
    room, code = new_room(cluster)
    # B pairs, reads the room (A is new to it) and joins on A's say-so alone.
    pair(cluster, "b", code)
    status = join_status(cluster["b"].deps, room)
    assert status["stage"] == "summary" and status["log_ready"]
    assert index_status(cluster, "b", room) == "pending"
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    assert stage(cluster, "b", room) == "joined"
    assert index_status(cluster, "b", room) == "member"
    # C needs the Full trust tick, then both A and B.
    pair(cluster, "c", code)
    cluster.clock.now += 1000  # C's request is dated after every pull it has made so far
    with pytest.raises(JoinError, match="I know these people"):
        confirm(cluster, "c", room, trust=False)
    assert confirm(cluster, "c", room)["stage"] == "requested"
    approve(cluster, "a", room, cluster["c"])
    status = advance(cluster["c"].deps, room)
    assert status["stage"] == "requested"
    assert [p["key"] for p in status["votes"]["waiting_on"]] == [cluster["b"].key]
    content = cluster["c"].engine.content
    assert not content.can_post(room, "chat")
    approve(cluster, "b", room, cluster["c"])
    # Admitted in the log, but no pull from a member other than the inviter since the request.
    assert stage(cluster, "c", room) == "syncing"
    assert index_status(cluster, "c", room) == "pending"
    cluster["c"].engine.ticker.last_ok[room, cluster["b"].node] = cluster.clock.now + 1
    assert advance(cluster["c"].deps, room)["stage"] == "joined"
    assert index_status(cluster, "c", room) == "member"
    assert content.can_post(room, "chat")


def test_a_raise_after_the_confirm_waits_for_the_joiners_opt_in(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster, "secure")
    pair(cluster, "b", code)
    confirm(cluster, "b", room)  # B saw and confirmed Secure
    a, b = cluster["a"].deps, cluster["b"].deps
    raised = {"mode": "full_trust"}
    cluster.settle()  # A has the request first, so the raise is ordered between it and the vote
    sign_and_append(a.engine, a.identity, room, "mode_change", raised, int(cluster.clock.now))
    approve(cluster, "a", room, cluster["b"])
    assert stage(cluster, "b", room) == "joined"
    state = b.engine.rooms.get(room).view.current()
    assert (state.mode, state.member_modes[cluster["b"].key]) == ("full_trust", "secure")
    content = b.engine.content  # files and skills gates treat B as Secure
    assert content.can_post(room, "chat") and not content.can_post(room, "file_version")
    sign_and_append(b.engine, b.identity, room, "opt_in", raised, int(cluster.clock.now))
    assert content.can_post(room, "file_version")


def test_override_with_member_offline(join_cluster):
    cluster = join_cluster("abcd")
    room, code = new_room(cluster)
    for name in "bc":
        pair(cluster, name, code)
        confirm(cluster, name, room)
        for voter in "abc"[: "bc".index(name) + 1]:
            approve(cluster, voter, room, cluster[name])
        assert stage(cluster, name, room) == "joined"
    cluster.offline("b")
    pair(cluster, "d", code)
    confirm(cluster, "d", room)
    approve(cluster, "a", room, cluster["d"], choice="override")
    assert stage(cluster, "d", room) == "joined"  # C, not the inviter, vouched for the log
    assert index_status(cluster, "d", room) == "member"


@pytest.mark.parametrize("reconfirm", ["confirm", "decline"])
def test_reconfirm_when_unknown_member_joined_first(join_cluster, reconfirm):
    cluster = join_cluster("abcd")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    pair(cluster, "c", code)  # C sees {A, B}
    confirm(cluster, "c", room)
    pair(cluster, "d", code)
    confirm(cluster, "d", room)
    for joiner in "dc":  # D is admitted before C
        for voter in "ab":
            approve(cluster, voter, room, cluster[joiner])
    assert stage(cluster, "c", room) == "confirm_again"
    status = join_status(cluster["c"].deps, room)
    assert [p["key"] for p in status["unknown_members"]] == [cluster["d"].key]
    assert index_status(cluster, "c", room) == "pending"
    if reconfirm == "confirm":
        assert confirm(cluster, "c", room)["stage"] in ("requested", "syncing", "joined")
        assert stage(cluster, "c", room) == "joined"
    else:
        assert decline_join(cluster["c"].deps, room) == {"declined": "left"}
        assert index_status(cluster, "c", room) == "removed"
        cluster.settle()
        state = cluster["a"].engine.rooms.get(room).view.current()
        assert cluster["c"].key not in state.members


@pytest.mark.parametrize("when", ["syncing", "confirm_again"])
def test_someone_kicked_before_they_were_in_reads_removed(join_cluster, when):
    cluster = join_cluster("abc")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    pair(cluster, "c", code)  # C's summary shows only A
    if when == "confirm_again":
        confirm(cluster, "c", room)
        approve(cluster, "a", room, cluster["b"])  # B is let in first
        approve(cluster, "a", room, cluster["c"])
    else:
        approve(cluster, "a", room, cluster["b"])
        cluster.offline("b")  # before C asks, so C never pulls from B since
        cluster.clock.now += 1000
        confirm(cluster, "c", room)
        approve(cluster, "a", room, cluster["c"], choice="override")
    assert stage(cluster, "c", room) == when
    a = cluster["a"].deps
    cut = {"member": cluster["c"].key, "last_aseq": None, "last_item": None}
    sign_and_append(a.engine, a.identity, room, "kick", cut, int(cluster.clock.now))
    for _ in range(2):  # the second read is of the kept stage
        assert stage(cluster, "c", room) == "refused"
        assert join_status(cluster["c"].deps, room)["text"] == "You were removed from this room."
    assert decline_join(cluster["c"].deps, room) == {"declined": "forgotten"}


def test_revoked_code_refuses_confirm(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    code_entry = cluster["a"].host.codes()[0]["code_entry"]
    revoke_code(cluster["a"].deps, room, code_entry)
    cluster.settle()
    log = cluster["b"].engine.rooms.get(room).log
    before = len(log.hashes())
    with pytest.raises(JoinError, match="no longer works"):
        confirm(cluster, "b", room)
    assert len(log.hashes()) == before


def test_rejoin_without_the_folder_is_refused_and_the_row_kept(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    node, state_dir = cluster["b"], cluster["b"].install.state_dir
    update_room(state_dir, room, status="removed")
    folder = Path(get_room(state_dir, room).folder)
    folder.rename(folder.with_name("moved"))
    node.engine.rooms = RoomSet(state_dir, node.key)  # the next start
    node.engine.rooms.reload()
    with pytest.raises(JoinError) as refusal:
        pair(cluster, "b", code)
    assert str(refusal.value) == FOLDER_MISSING
    assert index_status(cluster, "b", room) == "removed"


def test_confirm_after_the_pairing_window_asks_to_pair_again(join_cluster):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    cluster.clock.now += PAIRED_TTL_S + 1
    with pytest.raises(JoinError, match="Pair again"):
        confirm(cluster, "b", room)


def test_failed_index_write_is_retried_on_the_next_advance(join_cluster, monkeypatch):
    cluster = join_cluster("ab")
    room, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", room)
    approve(cluster, "a", room, cluster["b"])
    deps, state_dir = cluster["b"].deps, cluster["b"].install.state_dir
    real = progress_module.update_room
    calls = []

    def fail_once(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk full")
        return real(*args, **kwargs)

    monkeypatch.setattr(progress_module, "update_room", fail_once)
    with pytest.raises(JoinError):
        stage(cluster, "b", room)
    assert (
        load_record(state_dir, room).stage == "joined"
        and index_status(cluster, "b", room) == "pending"
    )
    assert advance(deps, room)["stage"] == "joined"
    assert index_status(cluster, "b", room) == "member"
