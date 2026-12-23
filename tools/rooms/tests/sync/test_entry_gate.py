"""The entry gate: junk is never stored; departed keys and joins by new keys are capped."""

import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.join_pass import PASS_PUB, pass_sig
from fakes.rules_script import CONFIRMED_MODE
from fakes.sync_room import ZERO_HASH, RoomLog, Signer, node_id, register
from fakes.sync_room import new_signer as signer
from fakes.sync_room import signed_entry as entry

from signal_rooms.log import LOG_KIND, EntryHeader, make_entry_body
from signal_rooms.log.rules import PassClaim, sign_pass
from signal_rooms.signing import record_hash, sign_record, verify_record
from signal_rooms.sync import OpenRoom
from signal_rooms.sync.rooms import trial
from signal_rooms.sync.rooms.join_binding import Ancestry, binding_problem

BAD_SIG = "B" + "A" * 85 + "=="  # well-formed, but not a pass under any key


def junk(room: str, parent: str, seq: int = 1) -> dict:
    """A validly signed entry by a throwaway key that was never a member."""
    body = make_entry_body("clear", EntryHeader(room, parent, seq, 1), {})
    return sign_record(Ed25519PrivateKey.generate(), LOG_KIND, body).to_json()


def join_request(by: Signer, log: RoomLog, parent: str, seq: int = 1) -> tuple[dict, str]:
    return entry(
        by, log, parent, seq, "join_request", **log.request_fields(by, log.now + 100 + seq)
    )


def room_of(tmp_path, log: RoomLog, own: Signer, extra: list[dict] = ()) -> OpenRoom:
    """B's replica holding the log and `extra`."""
    entry_ = register(tmp_path / "st", tmp_path / "home", log, log.records() + list(extra))
    room = OpenRoom(entry_, own.pub)
    room.load()
    return room


def departed_room(tmp_path, how: str) -> tuple[RoomLog, OpenRoom, list[Signer], Signer, str]:
    """A (owner), B and C in a room ten days old (its code is dead), then one key departs.

    Returns the log, B's replica, [A, B, C], the departed key and the place just before it went.
    """
    a, b, c = signer(1), signer(2), signer(3)
    log = RoomLog(a, now=int(time.time()) - 10 * 86400)
    log.join(b, [a])
    log.join(c, [a, b])
    before = log.head
    assert before is not None
    if how == "kicked":
        log.kick(a, c)
    elif how == "left":
        log.add(c, "leave", last_aseq=None, last_item=None)
    else:  # the recovery key hands A's ownership to a new key
        log.rotate(signer(4))
    departed = a if how == "rotated out" else c
    return log, room_of(tmp_path, log, b), [a, b, c], departed, before


def test_junk_entries_from_a_peer_are_not_stored(make_cluster):
    cluster = make_cluster("ab", partial=("b",))
    cluster.open_doors()
    room = cluster["b"].room
    create = room.log.hashes()[0]
    orphans = [junk(cluster.room_id, f"{i:064x}") for i in range(5)]  # parent never held
    # parent held, authors never members: a flood from throwaway keys
    no_standing = [junk(cluster.room_id, create, seq) for seq in range(1, 21)]
    junk_records = orphans + no_standing  # a whole reply (a cut one blames nobody)
    vetted = room.add_entries(junk_records, [record_hash(r) for r in junk_records])
    assert (vetted.records, vetted.bad) == ([], 25)
    assert room.log.hashes() == [create]  # nothing stored, so nothing hides the real tips
    report = cluster["b"].engine.pull(cluster.room_id, cluster["a"].install.link.node_id)
    assert report.ok and room.tips() == [cluster.log.head]


def send_forks(room, log, departed, parent, reply: tuple[int, int, bool], seq: int):
    """One reply: `junk` throwaway-key entries chained on `parent`, then `forks` departed-key
    entries on top (left out but still asked for when `cut`). Returns what the gate did."""
    junk_count, fork_count, cut = reply
    chain = []
    for _ in range(junk_count):
        chain.append(junk(log.room, record_hash(chain[-1]) if chain else parent))
    top = record_hash(chain[-1]) if chain else parent
    forks = []
    while len(forks) < fork_count:
        seq += 1
        record, fork_hash = entry(departed, log, top, seq, "opt_in", mode="chat_only")
        if fork_hash > top:  # sorts after the junk it sits on, as a held pass would see it
            forks.append(record)
    records = chain + ([] if cut else forks)
    return room.add_entries(records, [record_hash(r) for r in forks])


@pytest.mark.parametrize(
    ("how", "replies", "expected"),
    [
        ("kicked", [(0, 20, False)], (5, 0, 15)),
        ("left", [(0, 20, False)], (5, 0, 15)),
        ("rotated out", [(0, 20, False)], (5, 0, 15)),
        # throwaway keys' entries under one fork count against its cap (no offense: the
        # forwarder can't tell), and a reply cut before the fork blames nobody either
        ("kicked", [(20, 1, False)], (0, 0, 21)),
        ("kicked", [(20, 1, True)], (0, 0, 20)),
        # junk carried in by an earlier reply still counts (a junk key's walk mustn't take it)
        ("kicked", [(3, 1, False), (1, 1, False)], (0, 0, 2)),
    ],
)
def test_departed_keys_forks_are_stored_up_to_its_cap(
    tmp_path, monkeypatch, how, replies, expected
):
    log, room, _, departed, before = departed_room(tmp_path, how)
    assert departed.pub not in room.view.current().members
    joins = [h for h in room.log.hashes() if room.log.get(h).body["op"] == "join_request"]
    own_joins = sum(1 for h in joins if room.log.get(h).author == departed.pub)
    # its placed history doesn't count, except its joins
    monkeypatch.setattr(trial, "MAX_DEPARTED_ENTRIES", 5 + own_joins)
    # the departed key forks from before it went (concurrent with its kick, leave or rotate)
    for index, reply in enumerate(replies):
        vetted = send_forks(room, log, departed, before, reply, 50 + 1000 * index)
    assert (len(vetted.records), vetted.bad, len(vetted.skipped)) == expected


@pytest.mark.parametrize("case", ["stranger's join on top", "own rejoin on top", "chained rejoins"])
def test_placed_joins_dont_lift_a_departed_keys_cap(tmp_path, monkeypatch, case):
    # Regression: a join places on a live code whoever signs it, so one on a kicked key's forks
    # made them "built on by a placed entry" and uncapped, and the key's own rejoins weren't
    # capped at all.
    monkeypatch.setattr(trial, "MAX_DEPARTED_ENTRIES", 5)
    a, b, d = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    log.join(d, [a, b])
    log.kick(a, d)
    room = room_of(tmp_path, log, b)
    parent, records = log.head, []
    for seq in range(1, 21 if case == "chained rejoins" else 41):  # D's chained forks
        if case == "chained rejoins":
            record, parent = entry(
                d, log, parent, seq, "join_request",
                **log.request_fields(d, log.now + 100 + seq, endpoint=node_id(seq)),
            )  # fmt: skip
        else:
            record, parent = entry(d, log, parent, seq, "device_rebind", endpoint=node_id(seq))
        records.append(record)
    if case != "chained rejoins":  # a placed join on top of them
        record, parent = join_request(
            signer(7) if case.startswith("stranger") else d, log, parent, 99
        )
        records.append(record)
    vetted = room.add_entries(records, [parent])
    assert len(vetted.records) <= 5 and vetted.bad == 0


@pytest.mark.parametrize(
    ("junk_under", "expected"),
    [
        (0, (trial.MAX_NEW_JOINS, 0, 2)),
        # a join on throwaway keys' entries would carry them in uncounted: skipped, junk bad
        (20, (0, 20, trial.MAX_NEW_JOINS + 2)),
    ],
)
def test_joins_by_new_keys_nothing_vouches_for_are_capped_per_reply(tmp_path, junk_under, expected):
    a, b = signer(1), signer(2)
    log = RoomLog(a)
    log.join(b, [a])
    room = room_of(tmp_path, log, b)
    chain = []
    for _ in range(junk_under):
        chain.append(junk(log.room, record_hash(chain[-1]) if chain else log.head))
    parent = record_hash(chain[-1]) if chain else log.head
    count = trial.MAX_NEW_JOINS + 2
    joins = [join_request(signer(100 + i), log, parent)[0] for i in range(count)]
    vetted = room.add_entries(chain + joins, [record_hash(r) for r in joins])
    assert (len(vetted.records), vetted.bad, len(vetted.skipped)) == expected


def _unbound_fields(case: str, log: RoomLog, by: Signer, ts: int) -> tuple[str, dict]:
    """(op, fields) of a join `by` signs that its code or invite doesn't bind."""
    if case == "invite_accept by a non-invitee":
        invitee = signer(50)
        invite = log.add(
            log.owner, "invite", invitee=invitee.pub, name="I", expires=log.now + 900,
            pass_key=PASS_PUB,
        )  # fmt: skip
        sig = pass_sig(log.room, invite, by.pub, by.node, ts)
        fields = {"invite": invite, "endpoint": by.node, "name": "J", "summary": ZERO_HASH}
        return "invite_accept", {**fields, "mode": CONFIRMED_MODE, "pass_sig": sig}
    fields = log.request_fields(by, ts)
    if case == "pass by the wrong key":
        claim = PassClaim(log.room, log.code, by.pub, by.node, ts)
        return "join_request", {
            **fields,
            "pass_sig": sign_pass(Ed25519PrivateKey.generate(), claim),
        }
    if case == "names an entry of the wrong kind":
        return "join_request", {**fields, "via": log.room}  # the create entry, an ancestor
    return "join_request", {**fields, "endpoint": "cd" * 32}  # changed after signing


@pytest.mark.parametrize(
    "case",
    [
        "pass by the wrong key",
        "endpoint changed after signing",
        "invite_accept by a non-invitee",
        "names an entry of the wrong kind",
    ],
)
def test_unbound_joins_are_bad(tmp_path, case):
    a, b, honest, bad = signer(1), signer(2), signer(3), signer(4)
    log = RoomLog(a)
    log.join(b, [a])
    op, fields = _unbound_fields(case, log, bad, log.now + 101)
    room = room_of(tmp_path, log, b)  # built after the invite, if any, so b holds it
    bad_record, bad_hash = entry(bad, log, log.head, 1, op, **fields)
    good_record, good_hash = join_request(honest, log, log.head)
    vetted = room.add_entries([bad_record, good_record], [bad_hash, good_hash])
    assert [record_hash(r) for r in vetted.records] == [good_hash]
    # A wrong-kind name is left to the trial (never placed, a stranger: skipped, no offense).
    assert vetted.bad == (0 if case == "names an entry of the wrong kind" else 1)


def test_join_naming_a_code_it_doesnt_build_on_is_judged_alike_by_every_replica(tmp_path):
    # Regression: the verdict used to depend on whether a replica held the named code_create
    # somewhere (not under the join), so a replica that held it charged the honest forwarder.
    a, b, joiner = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    code_x, x_hash = entry(
        a, log, log.head, 50, "code_create", code="cc" * 32, expires=log.now + 900,
        pass_key=PASS_PUB,
    )  # fmt: skip
    fields = {**log.request_fields(joiner, log.now + 101), "via": x_hash, "pass_sig": BAD_SIG}
    record, join_hash = entry(joiner, log, log.head, 1, "join_request", **fields)  # not under X
    without = room_of(tmp_path / "r1", log, b)
    holding = room_of(tmp_path / "r2", log, b, [code_x])
    verdicts = [r.add_entries([record], [join_hash]) for r in (without, holding)]
    assert verdicts[0] == verdicts[1]


def test_join_naming_a_hash_nobody_holds_costs_one_lookup_and_no_offense(tmp_path):
    a, b, joiner = signer(1), signer(2), signer(3)
    log = RoomLog(a)
    log.join(b, [a])
    fields = {**log.request_fields(joiner, log.now + 101), "via": "dd" * 32}
    record, join_hash = entry(joiner, log, log.head, 1, "join_request", **fields)
    looked_up = []

    def lookup(entry_hash):
        looked_up.append(entry_hash)

    assert binding_problem(verify_record(record, kind=LOG_KIND), Ancestry(lookup)) is None
    assert looked_up == ["dd" * 32]  # no walk up the chain
    vetted = room_of(tmp_path, log, b).add_entries([record], [join_hash])
    assert vetted.bad == 0
