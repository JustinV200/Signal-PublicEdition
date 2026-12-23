"""Random rooms, with our replica often behind, checked against a model of the rule.

The model is written from README.md's promises, not from the stamps: it walks the placed order and
the state after each entry. A failure names its seed.
"""

import json
import os
import random
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

import pytest
from fakes.agreed_room import engine_for, view_of
from fakes.fake_rules import DagBuilder
from fakes.rules_script import (
    M1,
    NODE,
    OWNER,
    RECOVERY,
    RECOVERY2,
    A,
    B,
    C,
    D,
    defaults,
    recovery_key,
    recovery_sig,
)
from fakes.stub_records import stub_verify

from signal_rooms.choices import OUT, change_choices, read_choices
from signal_rooms.choices.agreement import agreement_of
from signal_rooms.log.rules import MODE_LEVELS, effective_mode
from signal_rooms.store import room_settings

ROOM_ID = "ab" * 32
# Raise the count when the log rules, sync or choices change (300 or more).
SEEDS = int(os.environ.get("SIGNAL_ROOMS_RANDOM_SEEDS", "100"))
STEPS, SEEDS_PER_CASE = 40, 50
ELSEWHERE = "dd" * 32
MODES = ("chat_only", "secure", "full_trust")
# We are A. C never holds any power, so it can only make refused entries.
PEOPLE = (OWNER, M1, B, A)
NEW_KEYS = (D, "12" * 32, "13" * 32)  # owner keys a rotate moves to
RECOVERY_KEYS = (RECOVERY2, "14" * 32, "15" * 32, "16" * 32, "17" * 32, "18" * 32)


class Facts(NamedTuple):
    """What the model says we had agreed to, in one replica's view of the log."""

    stay: str  # the request, or else the entry, our stay began with
    left: str | None  # the last placed entry that took us out of the members
    lowered: str | None  # the last placed lowering to below our mode since `stay`
    mode: str


def facts_of(view, records) -> Facts | None:
    """None unless we are a member of a live room on this device."""
    if view.room_id is None:
        return None
    state = view.current()
    if A not in state.members or state.ended or state.endpoints.get(A) != NODE:
        return None
    admitted_by = state.admitted[A]
    stay = records[admitted_by].body.get("request", admitted_by)
    mode = effective_mode(state, A)
    left = lowered = before = None
    for at, entry in enumerate(view.order):
        after = view.state_at(entry)
        if before is not None and A in before.members and A not in after.members:
            left = entry
        if (
            before is not None
            and at > view.position(stay)
            and MODE_LEVELS[after.mode] < MODE_LEVELS[before.mode]
            and MODE_LEVELS[after.mode] < MODE_LEVELS[mode]
        ):
            lowered = entry
        before = after
    return Facts(stay, left, lowered, mode)


class Room:
    """The whole log, as every member together has written it."""

    def __init__(self, rng: random.Random) -> None:
        self.rng, self.dag, self.records = rng, DagBuilder(), {}
        self.root = self.put(
            OWNER, "create", None, name="R", mode=rng.choice(["full_trust", "secure"]),
            endpoint=NODE, recovery_key=recovery_key(RECOVERY),
        )  # fmt: skip
        head = code = self.put(OWNER, "code_create", self.root)
        for who in (M1, B, C, A):
            request = self.put(who, "join_request", head, via=code)
            head = self.put(OWNER, "override", request, request=request)
        self.put(OWNER, "promote", head, member=M1)

    def put(self, who: str, op: str, on: str | None, **fields) -> str:
        entry = self.dag.add(who, op, on, **{**defaults(op, 1), **fields})
        self.records[entry] = stub_verify(self.dag.records[-1])
        return entry

    def act(self) -> None:
        """One member signs something, a third of the time on a random older parent, with the
        powers they had there."""
        view = view_of(self.records.values())
        older = self.rng.random() < 0.33
        parent = self.rng.choice(sorted(view.order)) if older else view.head
        state = view.state_at(parent)
        if state is None or not state.created:
            return
        choices = self.choices_at(state)
        if older:
            choices += self.rotates(state)
        if choices:
            who, op, fields = self.rng.choice(choices)
            self.put(who, op, parent, **fields)

    def choices_at(self, state) -> list[tuple[str, str, dict]]:
        rng, owner = self.rng, state.owner
        if state.recovery_pending:
            fresh = recovery_key(rng.choice(RECOVERY_KEYS))
            return [(owner, "recovery_commit", {"recovery_key": fresh})]
        out: list[tuple[str, str, dict]] = []
        admins = [owner, *sorted(state.managers)]
        codes = sorted(h for h, code in state.codes.items() if not code.revoked)
        pending = sorted(h for h, q in state.requests.items() if q.status == "pending")
        for who in PEOPLE:
            if who not in state.members and codes:
                out += [(who, "join_request", {"via": rng.choice(codes)})] * 3
        for admin in admins:
            for request in pending:  # also old ones, still pending
                out.append((admin, "override", {"request": request}))
            out.append((admin, "kick", {"member": A}))
            out.append((admin, "kick", {"member": rng.choice([M1, B])}))
            if not codes:
                out += [(admin, "code_create", {})] * 4
        out += [(owner, "mode_change", {"mode": rng.choice(MODES)})] * 3
        out.append((owner, "promote", {"member": rng.choice([M1, B])}))
        out += [(owner, "reinstate", {"member": k, "endpoint": NODE}) for k in sorted(state.kicked)]
        heirs = sorted(k for k in state.members if k in PEOPLE and k != owner)
        if heirs and state.recovery_key and rng.random() < 0.5:
            sig = recovery_sig(state.recovery_key["public_key"])
            stay = rng.random() < 0.5
            fields = {"to": rng.choice(heirs), "recovery_sig": sig, "stay_manager": stay}
            out.append((owner, "transfer", fields))
        for who in (A, B, M1):
            if who in state.members and who != owner:
                out.append((who, "leave", {}))
        if A in state.members:
            out += [(A, "opt_in", {"mode": state.mode})] * 3
            node = rng.choice([NODE, NODE, ELSEWHERE])
            out.append((A, "device_rebind", {"endpoint": node}))
        if C in state.members:  # refused: C has no power
            out += [(C, "kick", {"member": A}), (C, "mode_change", {"mode": "chat_only"})]
        return out

    def rotates(self, state) -> list[tuple[str, str, dict]]:
        """A rotate by the recovery key of that place (offered on older parents only)."""
        if state.recovery_key is None:
            return []
        used = {r.body.get("new_key") for r in self.records.values()}
        new = next((k for k in NEW_KEYS if k not in used), None)
        if new is None or self.rng.random() > 0.2:
            return []
        key = self.rng.choice(RECOVERY_KEYS)
        fields = {"new_key": new, "recovery_key": recovery_key(key)}
        return [(state.recovery_key["public_key"], "rotate_owner_key", fields)]


class Replica:
    """What our PC holds of the log, its saved choices, and what the model expects of them."""

    def __init__(self, room: Room, rng: random.Random, state_dir) -> None:
        self.room, self.rng, self.state_dir = room, rng, state_dir
        self.held = set(room.records)
        self.saved = None  # (facts, the hashes held) at the last save
        self.was_off = [True, True]  # membership group, mode group: read as off since the save

    def sync(self) -> None:
        """A random batch arrives, each entry with its ancestors."""
        hashes = sorted(self.room.records)
        for entry in self.rng.sample(hashes, self.rng.randint(1, len(hashes))):
            while entry is not None and entry not in self.held:
                self.held.add(entry)
                entry = self.room.records[entry].body["parent"]

    def step(self, seen: dict) -> None:
        engine = engine_for(self.room.records.values(), A, hashes=self.held)
        records = {h: self.room.records[h] for h in self.held}
        view = engine.rooms["room"].view
        facts = facts_of(view, records)
        agreement = agreement_of(engine, "room")
        assert (agreement == OUT) == (facts is None), "out and the model disagree"
        if agreement != OUT and self.rng.random() < 0.3:
            change_choices(
                self.state_dir, ROOM_ID, agreement,
                lambda s: replace(s, member_relay=True, tool_picks=("Read",)),
            )  # fmt: skip
            self.saved, self.was_off = (facts, frozenset(self.held)), [False, False]
        settings = read_choices(self.state_dir, ROOM_ID, agreement)
        on = (settings.member_relay, bool(settings.tool_picks))
        if self.saved is not None:
            self.check(on, facts, view, records, seen)

    def check(self, on, facts, view, records, seen: dict) -> None:
        then, held = self.saved
        new = [records[h] for h in self.held - held]
        for group, name in enumerate(("membership", "mode")):
            same = facts is not None and facts[:2] == then[:2]
            own_ops = {"leave", "device_rebind"}
            if group == 1:
                same = facts == then
                own_ops |= {"opt_in", "mode_change"}
            signed = any(r.author == A and r.body["op"] in own_ops for r in new)
            if on[group]:
                assert not signed, f"{name}: on, though we signed since"
                assert same and facts.stay in held, f"{name}: on, though what we agreed to ended"
                assert not self.was_off[group], f"{name}: came back on by itself"
                seen[name, "kept"] += 1
            elif not self.was_off[group]:  # judged at the read that first turns it off
                assert not (same and not signed), f"{name}: off, though nothing changed"
                assert not only_powerless(new, view), f"{name}: off by powerless keys"
                self.was_off[group] = True
                seen[name, "ended"] += 1


def only_powerless(new, view) -> bool:
    """Whether every entry in `new` is by a key that never was owner or manager, and is neither
    ours nor a recovery key."""
    states = [view.state_at(h) for h in view.order]
    powerful = {A}
    for state in states:
        powerful |= {state.owner, *state.managers}
        if state.recovery_key:
            powerful.add(state.recovery_key["public_key"])
    return bool(new) and all(r.author not in powerful for r in new)


@pytest.mark.parametrize("first", range(0, SEEDS, SEEDS_PER_CASE))
def test_random_rooms_keep_the_rule(monkeypatch, first):
    # The settings files live in memory: real ones (icacls, the wait for a missing one) cost
    # far more than the rules being tested.
    files: dict[Path, str] = {}

    def read(path):
        if path not in files:
            raise FileNotFoundError(path)
        return files[path]

    monkeypatch.setattr(room_settings, "read_text", read)
    monkeypatch.setattr(
        room_settings,
        "write_json_atomic",
        lambda path, data: files.update({path: json.dumps(data)}),
    )
    seen = {(g, k): 0 for g in ("membership", "mode") for k in ("kept", "ended")}
    for seed in range(first, first + SEEDS_PER_CASE):
        rng = random.Random(seed)
        room = Room(rng)
        replica = Replica(room, rng, Path(f"seed{seed}"))
        for step in range(STEPS):
            room.act()
            if rng.random() < 0.6:
                replica.sync()
            try:
                replica.step(seen)
            except AssertionError as error:
                raise AssertionError(f"seed {seed}, step {step}: {error}") from error
    assert all(seen.values()), seen  # the rooms reached both outcomes, or this proves nothing
