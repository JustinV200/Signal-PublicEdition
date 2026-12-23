"""A room in which honest people and a hostile plain member sign at random, for the admin tests.

One real install (the owner's) holds the log; the other people are keys that sign through the same
engine. `World.grow` adds random history, `World.action` picks a random admin action and
`World.act` runs it. Everything follows the seed except the keys, so a seed repeats the kind of
history, not its hashes. No pytest import.
"""

import random
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fakes.sync_cluster import Cluster
from fakes.sync_room import Signer, new_signer, node_id, signed_entry

from signal_rooms.log.rules import RoomState, is_manager, is_owner
from signal_rooms.membership import admin
from signal_rooms.membership.admin import AdminDeps, AdminError

PEOPLE = "abcdef"  # a owns the room, f starts outside it
HOSTILE = "c"  # a plain member who signs forks on old parents
GRANTS = ("invite", "approve_joins", "settings")
POWERS = ("invite", "shared_files", "clear")
MODES = ("chat_only", "read_only_agent", "secure", "full_trust")


@dataclass(frozen=True)
class Action:
    """One admin action: who signs it, its preview's op and fields, and the call itself."""

    who: str
    op: str
    fields: dict[str, Any]
    run: Callable[[AdminDeps, str], dict]


class World:
    """The room, its people and the seeded choices."""

    def __init__(self, make_cluster: Callable[..., Cluster], seed: int) -> None:
        self.rng = random.Random(seed)
        self.people = {name: new_signer(i + 1) for i, name in enumerate(PEOPLE)}
        cluster = make_cluster("a", mode="secure", prepare=self._prepare)
        self.log, self.engine = cluster.log, cluster["a"].engine
        self.room, self.room_id = cluster["a"].room, cluster.room_id
        self.home = Path(self.room.folder).parent
        self.state_dir = cluster["a"].install.state_dir
        self._signed = 0  # so every raw entry gets its own seq and time

    def _prepare(self, log: Any, signers: dict[str, Signer]) -> None:
        self.people["a"] = signers["a"]
        joined = [signers["a"]]
        for name in "bcde":
            log.join(self.people[name], joined)
            joined.append(self.people[name])

    def deps(self, name: str) -> AdminDeps:
        """The admin deps of `name`, on a clock that stands still between a preview and its act."""
        person = self.people[name]
        identity = SimpleNamespace(identity_key=person.key, identity_public_key=person.pub)
        now = float(self.log.now + 1_000 + self._signed)
        return AdminDeps(identity, self.state_dir, self.home, self.engine, lambda: now)

    @property
    def state(self) -> RoomState:
        """The room as it is now."""
        return self.room.view.current()

    def members(self) -> list[str]:
        return [n for n, p in self.people.items() if p.pub in self.state.members]

    def staff(self) -> list[str]:
        """The owner and the managers."""
        keys = {n: self.people[n].pub for n in self.members()}
        return [n for n, k in keys.items() if is_owner(self.state, k) or is_manager(self.state, k)]

    def raw(self, name: str, parent: str, op: str, /, **fields: Any) -> str:
        """`name` signs an entry at `parent` without asking the signer whether it holds up."""
        self._signed += 1
        record, entry = signed_entry(
            self.people[name], self.log, parent, 100 + self._signed, op, **fields
        )
        self.room.append(record)
        return entry

    def grow(self, steps: int) -> None:
        """Add `steps` random steps: joins, honest admin actions and the hostile member's forks."""
        for _ in range(steps):
            pick = self.rng.random()
            if pick < 0.35 and HOSTILE in self.members():
                self._fork()
            elif pick < 0.5:
                self._join()
            else:
                with suppress(AdminError):  # not allowed today: people try things
                    self.act(self.action())

    def _fork(self) -> None:
        """The hostile member signs a few entries on one old parent, hoping one sorts last."""
        order = self.room.view.order
        parent = self.rng.choice(order[-10:] if self.rng.random() < 0.7 else order)
        for _ in range(self.rng.randint(1, 5)):
            node = node_id(self.rng.getrandbits(200))
            parent_now = parent if self.rng.random() < 0.8 else self.rng.choice(order)
            self.raw(HOSTILE, parent_now, "device_rebind", endpoint=node)

    def _join(self) -> None:
        """Someone outside asks to join; members approve side by side, or a manager overrides."""
        state = self.state
        outside = [n for n, p in self.people.items() if p.pub not in state.members]
        if not outside or not self.staff():
            return
        name, person = outside[0], self.people[outside[0]]
        ts = self.log.now + 100 + 100 + self._signed + 1
        fields = self.log.request_fields(person, ts=ts)
        request = self.raw(name, self.room.view.head, "join_request", **fields)
        if self.rng.random() < 0.4:
            self.raw(self.rng.choice(self.staff()), request, "override", request=request)
            return
        voters, at = self.members(), request
        self.rng.shuffle(voters)
        for voter in voters:
            entry = self.raw(voter, at, "approve", request=request)
            at = entry if self.rng.random() < 0.6 else request

    def action(self) -> Action:
        """A random action by the owner or a manager (it may not be allowed)."""
        rng, who = self.rng, self.rng.choice(self.staff())
        others = [n for n in PEOPLE if n not in ("a", who)]
        target = self.people[rng.choice(others)].pub
        member = {"member": target}
        grant, mode, on = rng.choice(GRANTS), rng.choice(MODES), rng.random() < 0.6
        powers = [p for p in POWERS if rng.random() < 0.5]
        name = f"room {rng.getrandbits(32)}"
        actions = [
            Action(who, "kick", member, lambda d, r: admin.kick(d, r, target)),
            Action(who, "promote", member, lambda d, r: admin.promote(d, r, target)),
            Action(who, "demote", member, lambda d, r: admin.demote(d, r, target)),
            Action(who, "reinstate", member, lambda d, r: admin.reinstate(d, r, target)),
            Action(
                who,
                "grant" if on else "revoke",
                {**member, "grant": grant},
                lambda d, r: admin.set_grant(d, r, target, grant, on),
            ),
            Action(
                who,
                "manager_powers",
                {**member, "powers": powers},
                lambda d, r: admin.set_powers(d, r, target, powers),
            ),
            Action(
                who,
                "setting",
                {"key": "name", "value": name},
                lambda d, r: admin.change_setting(d, r, "name", name),
            ),
            Action(who, "mode_change", {"mode": mode}, lambda d, r: admin.change_mode(d, r, mode)),
        ]
        picked = rng.choice(actions)
        # Powers, modes and demotions are the owner's; let the owner try them more often.
        is_owners = picked.op in ("promote", "demote", "reinstate", "manager_powers", "mode_change")
        return replace(picked, who="a") if is_owners and rng.random() < 0.8 else picked

    def act(self, action: Action) -> dict:
        """Run `action` for real."""
        self._signed += 1
        return action.run(self.deps(action.who), self.room_id)
