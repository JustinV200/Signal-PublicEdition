"""The gate's trial replay: valid entries spread, and every replica ends up holding the same."""

import pytest
from fakes.sync_room import RoomLog, Signer, node_id, register
from fakes.sync_room import new_signer as signer
from fakes.sync_room import signed_entry as entry

from signal_rooms.content import item_bundle
from signal_rooms.log import LOG_KIND, EntryHeader, make_entry_body
from signal_rooms.log.recovery import (
    derive_recovery_key,
    new_recovery,
    recovery_commit,
    sign_recovery,
)
from signal_rooms.signing import record_hash, sign_record
from signal_rooms.sync import OpenRoom
from signal_rooms.sync.rooms import trial, wanted_entries


def replica(tmp_path, tag: str, log: RoomLog, own, records: list[dict]) -> OpenRoom:
    """`own`'s replica of the room holding `records`."""
    room = OpenRoom(register(tmp_path / f"s{tag}", tmp_path / f"h{tag}", log, records), own.pub)
    room.load()
    return room


@pytest.mark.parametrize("who", ["joiner", "new owner"])
def test_first_entry_in_the_same_reply_as_its_admission_is_stored(tmp_path, who):
    a, b, j = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    held = len(log.entries)
    if who == "joiner":
        log.join(j, [a, b])  # request and both approvals
        log.add(j, "device_rebind", endpoint="11" * 32)
    else:
        log.rotate(j)
        log.add(j, "mode_change", mode="secure")
    room = replica(tmp_path, "b", log, b, log.records(held))
    new = log.records()[held:]
    vetted = room.add_entries(new, [log.head])
    assert (len(vetted.records), vetted.bad) == (len(new), 0)
    assert room.view.head == log.head


def test_unplaced_entry_that_anchors_a_rival_converges(tmp_path):
    # Regression: M3's setting Z builds on M1's Y; even if Z doesn't place, it anchors Y over
    # M2's rival W. A replica that skipped Z ordered W first and diverged for good.
    o, m1, m2, m3, r = (signer(i) for i in range(1, 6))
    log = RoomLog(o)
    log.join(m2, [o])
    log.join(m1, [o, m2])
    log.join(m3, [o, m2, m1])
    log.join(r, [o, m2, m1, m3])
    for manager in (m2, m1, m3):
        log.add(o, "promote", member=manager.pub)
    base, head = log.records(), log.head
    y, y_hash = entry(m1, log, head, 50, "setting", key="model", value="from-m1")
    w, w_hash = entry(m2, log, head, 50, "setting", key="model", value="from-m2")
    z, z_hash = entry(m3, log, y_hash, 50, "setting", key="name", value="from-m3")
    o2, o2_hash = entry(o, log, head, 50, "setting", key="name", value="from-o")
    full = replica(tmp_path, "m3", log, m3, base + [y, z, w, o2])
    pulled = replica(tmp_path, "m2", log, m2, base + [w])
    vetted = pulled.add_entries([y, z, o2, w], [z_hash, o2_hash, w_hash])
    assert vetted.bad == 0 and pulled.log.get(z_hash) is not None
    assert pulled.view.current() == full.view.current()


def test_kicked_members_item_on_a_dropped_entry_gets_one_verdict(tmp_path):
    # Regression: P's opt-in E is dropped by a concurrent kick whose cut-off covers P's item I
    # (head E). A replica that never stored E left I pending forever; the other accepted it.
    o, p, q, r = (signer(i) for i in range(1, 5))
    log = RoomLog(o, mode="read_only_agent")
    log.join(p, [o])
    log.join(q, [o, p])
    log.join(r, [o, p, q])
    log.set_mode("full_trust")
    base, head = log.records(), log.head
    e, e_hash = entry(p, log, head, 50, "opt_in", mode="full_trust")
    on_p = replica(tmp_path, "p", log, p, base + [e])
    item = on_p.items.post(p.key, on_p.view, "chat", {"text": "hi"}, p.node, log.now + 50)
    bundle = item_bundle(item, {"text": "hi"})
    kick, kick_hash = entry(
        o, log, head, 50, "kick", member=p.pub, last_aseq=1, last_item=item.hash
    )
    on_q = replica(tmp_path, "q", log, q, base)  # E, then the item, then the kick
    on_q.add_entries([e], [e_hash])
    on_q.receive_items([bundle])
    on_q.add_entries([kick], [kick_hash])
    on_r = replica(tmp_path, "r", log, r, base + [kick])  # the kick, the item, then E from Q
    on_r.receive_items([bundle])
    on_r.add_entries([e], wanted_entries(on_r, on_q.tips()))
    assert on_q.items.verdict(item.hash) == on_r.items.verdict(item.hash)


def test_joiners_entry_after_its_admission_lost_to_a_kick_is_no_offense(tmp_path):
    # Regression: M overrides J's join while O kicks M. Where the kick wins J never becomes a
    # member, and J's next entry from an honest holder was counted bad on every pull.
    o, m, b, c, j = (signer(i) for i in range(1, 6))
    log = RoomLog(o)
    log.join(m, [o])
    log.join(b, [o, m])
    log.join(c, [o, m, b])
    log.add(o, "promote", member=m.pub)
    base, head = log.records(), log.head
    request, request_hash = entry(
        j, log, head, 1, "join_request", **log.request_fields(j, log.now + 101)
    )
    override, override_hash = entry(m, log, request_hash, 40, "override", request=request_hash)
    opt_in, opt_in_hash = entry(j, log, override_hash, 2, "opt_in", mode="secure")
    kick, _ = entry(o, log, head, 40, "kick", member=m.pub, last_aseq=None, last_item=None)
    room = replica(tmp_path, "b", log, b, base + [kick])
    vetted = room.add_entries([request, override, opt_in], [opt_in_hash])
    assert (vetted.bad, vetted.skipped) == (0, {opt_in_hash})


@pytest.mark.parametrize(
    "case", ["key minted by a refused commit", "rotate by a frozen key", "frozen transfer's heir"]
)
def test_recovery_keys_from_unplaced_commits_anchor_nothing(tmp_path, case):
    # Regression: a kicked key's refused recovery_commit anchored the key it committed, which
    # got its own cap and could commit more without end; now its entries are only skipped.
    # A rotate by a key that a frozen honest rotate, or the heir of a frozen transfer,
    # committed is no offense either (an honest replica may hold it).
    a, b, c = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    log.join(c, [a, b])
    held, spent, before = len(log.entries), log.recovery, log.head
    if case == "key minted by a refused commit":
        log.kick(a, c)
        minted = derive_recovery_key(new_recovery().code)
        commit, _ = entry(
            c, log, before, 50, "recovery_commit", recovery_key=recovery_commit(minted)
        )
        room = replica(tmp_path, "b", log, b, log.records() + [commit])
        reply = [entry(Signer(minted, ""), log, before, 1, "clear")[0]]
        target = record_hash(reply[0])  # skipped as tied, never stored
    else:
        log.add(a, "mode_change", mode="secure")
        if case == "rotate by a frozen key":
            log.rotate(signer(7))  # honest use of K0 commits K1 ...
        else:
            transfer_with_code(log, a, c)  # honest use of K0; C commits K1 ...
            log.recovery = derive_recovery_key(new_recovery().code)
            log.add(c, "recovery_commit", recovery_key=recovery_commit(log.recovery))
        log.rotate(signer(8))  # ... and K1 is used in turn
        honest = log.records()[held:]
        log.head, log.recovery = before, spent
        log.rotate(signer(9))  # a thief with spent K0 freezes both K0 uses
        room = replica(tmp_path, "d", log, c, log.records(held))
        reply = honest + [log.entries[-1]]
        target = record_hash(honest[-1])
    vetted = room.add_entries(reply, [record_hash(r) for r in reply])
    assert (vetted.bad, room.log.get(target)) == (0, None)


def transfer_with_code(log: RoomLog, owner, heir) -> None:
    """Append `owner`'s transfer to `heir`, signed with the current recovery code."""
    header = EntryHeader(log.room, log.head, 90, log.now + 90)
    placeholder = sign_recovery(log.recovery, owner.pub, {})  # the schema wants the field
    fields = {"to": heir.pub, "stay_manager": True, "recovery_sig": placeholder}
    body = dict(make_entry_body("transfer", header, fields))
    body["recovery_sig"] = sign_recovery(log.recovery, owner.pub, body)  # signs the real body
    record = sign_record(owner.key, LOG_KIND, body)
    log.entries.append(record.to_json())
    log.head = record.hash


def test_member_entry_on_long_lived_departed_key_converges(tmp_path, monkeypatch):
    # Regression: D's placed history filled its cap, so after a concurrent kick unplaced D's
    # entry X, the cap dropped X and with it M's placed entry Z on X: the replicas diverged.
    monkeypatch.setattr(trial, "MAX_DEPARTED_ENTRIES", 5)
    o, b, d, m = (signer(i) for i in range(1, 5))
    log = RoomLog(o)
    log.join(b, [o])
    log.join(d, [o, b])
    log.join(m, [o, b, d])
    for i in range(6):
        log.add(d, "device_rebind", endpoint=node_id(i + 1))
    base, head = log.records(), log.head
    x, x_hash = entry(d, log, head, 50, "device_rebind", endpoint="cd" * 32)
    z, z_hash = entry(m, log, x_hash, 50, "device_rebind", endpoint="ef" * 32)
    kick, _ = entry(o, log, head, 60, "kick", member=d.pub, last_aseq=None, last_item=None)
    full = replica(tmp_path, "m", log, m, base + [kick, x, z])
    pulled = replica(tmp_path, "b", log, b, base + [kick])
    pulled.add_entries([x, z], [z_hash])
    assert pulled.view.current() == full.view.current()


def test_spent_code_used_twice_freezes_every_replica_alike(tmp_path):
    a, b, c = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    log.join(c, [a, b])
    spent, before, held = log.recovery, log.head, len(log.entries)
    log.add(a, "mode_change", mode="secure")
    honest = log.rotate(signer(7))  # the owner uses the code
    honest_part = log.records()[held:]
    log.head, log.recovery = before, spent
    thief = log.rotate(signer(8))  # a thief with the spent code, at an earlier place
    thief_record = log.entries[-1]
    rx = replica(tmp_path, "x", log, c, log.records(held))  # X hears the thief first
    rx.add_entries([thief_record], [thief])
    rx.add_entries(honest_part, [honest])
    rb = replica(tmp_path, "b", log, b, log.records(held) + honest_part)
    rb.add_entries([thief_record], [thief])
    assert rb.log.get(thief) is not None and rx.log.get(honest) is not None
    assert rx.view.current().owner == rb.view.current().owner == a.pub  # both uses freeze


def test_join_dropped_by_a_concurrent_revoke_is_no_offense(tmp_path):
    a, b, j = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    revoke, _ = entry(a, log, log.head, 50, "code_revoke", code_entry=log.code)
    join, join_hash = entry(
        j, log, log.head, 1, "join_request", **log.request_fields(j, log.now + 101)
    )
    room = replica(tmp_path, "a", log, a, log.records() + [revoke])
    vetted = room.add_entries([join], [join_hash])
    assert (len(vetted.records), vetted.bad, vetted.skipped) == (0, 0, {join_hash})


def test_rotate_spreads_by_pull_and_voids_a_kick_on_the_kicked_replica(make_cluster):
    cluster = make_cluster("abc")
    cluster.settle()
    log = cluster.log
    before = log.head
    log.kick(cluster["a"].signer, cluster["c"].signer)  # A's key, stolen, kicks C
    cluster.feed("c")
    assert cluster["c"].room.own_status() == "kicked"
    log.head = before  # the recovery key moves the owner key from before the kick
    rotate = log.rotate(signer(9))
    cluster.feed("b")
    report = cluster["c"].engine.pull(cluster.room_id, cluster["b"].install.link.node_id)
    assert report.ok and report.bad == 0
    assert cluster["c"].room.log.get(rotate) is not None
    assert cluster["c"].room.own_status() == "member"  # the old key's kick is void


def test_many_honest_joins_catch_up_in_one_pull_without_offense(make_cluster):
    # Regression: the join cap counted placed honest joins, charging the owner offenses.
    cluster = make_cluster("abcdefghijk", partial=("k",))  # ten joins
    cluster.open_doors()
    report = cluster["k"].engine.pull(cluster.room_id, cluster["a"].install.link.node_id)
    assert report.ok and report.bad == 0
    assert cluster["k"].room.view.head == cluster.log.head
