"""Fake room rules and a DAG builder: stands in for U08 so order tests need no real rules.

Ops (bodies are envelope plus fields, not catalogue-valid; replay doesn't care):
create {recovery}, join, promote {member}, kick {member}, setting {key, value}, mode {value},
note {n}, rotate_owner_key {new_key}.
"""

from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from typing import Any

from fakes.stub_records import StubRecord, stub_record, stub_verify

ROTATE = "rotate_owner_key"


@dataclass(frozen=True)
class FakeState:
    """Who is who after some entries; every apply returns a new one."""

    owner: str | None = None
    managers: tuple[str, ...] = ()  # in promotion order
    members: frozenset[str] = frozenset()
    recovery: str | None = None
    settings: tuple[tuple[str, str], ...] = ()
    admitted: tuple[tuple[str, str], ...] = ()  # (key, hash of the entry that admitted it)


class FakeRules:
    """The `Rules` interface over `FakeState`."""

    def empty(self, room_id: str) -> FakeState:
        return FakeState()

    def check(self, state: FakeState, entry: Any) -> str | None:
        op, author, body = entry.op, entry.author, entry.body
        if op == "create":
            return "already created" if state.owner else None
        if state.owner is None:
            return "no room yet"
        if op == ROTATE:
            return None if author == state.recovery else "not the recovery key"
        if op == "join":
            return "already a member" if author in state.members else None
        if author not in state.members:
            return "not a member"
        if not entry.saw(dict(state.admitted).get(author, "")):
            return "didn't see the author's admission"  # mirrors U08's gate
        if op == "mode" and author != state.owner:
            return "not the owner"
        if op == "promote":
            ok = author == state.owner and self._plain(state, body["member"])
            return None if ok else "can't promote"
        if op == "kick":
            return None if self._may_kick(state, author, body["member"]) else "can't kick"
        return None

    def apply(self, state: FakeState, entry: Any) -> FakeState:
        op, author, body = entry.op, entry.author, entry.body
        if op == "create":
            admitted = ((author, entry.hash),)
            return FakeState(author, (), frozenset({author}), body["recovery"], (), admitted)
        if op == "join":
            admitted = self._admit(state, author, entry.hash)
            return replace(state, members=state.members | {author}, admitted=admitted)
        if op == "promote":
            return replace(state, managers=(*state.managers, body["member"]))
        if op == "kick":
            return replace(state, members=state.members - {body["member"]})
        if op in ("setting", "mode"):
            settings = dict(state.settings) | {body.get("key", "mode"): body["value"]}
            return replace(state, settings=tuple(sorted(settings.items())))
        if op == ROTATE:
            members = (state.members - {state.owner}) | {body["new_key"]}
            admitted = self._admit(state, body["new_key"], entry.hash)
            return replace(state, owner=body["new_key"], members=members, admitted=admitted)
        return state

    def rank(self, state: FakeState, entry: Any) -> tuple[int, int, int]:
        k = 0 if entry.op == "kick" else 1
        if entry.op == ROTATE:
            return (0, 0, 0)
        if entry.author == state.owner:
            return (1, 0, k)
        if entry.author in state.managers:
            return (2, state.managers.index(entry.author), k)
        return (3, 0, k)

    def subject(self, entry: Any) -> str | None:
        if entry.op == "setting":
            return f"setting:{entry.body['key']}"
        if entry.op == "mode":
            return "room"
        if entry.op in ("kick", "promote"):
            return f"member:{entry.body['member']}"
        return None

    def voided(self, graph: Any, states: Any) -> dict[str, frozenset[str]]:
        """Rotate -> old-key entries that aren't on its branch."""
        found = {}
        for state in states:
            for rotate in graph.entries.values():
                is_old = rotate.body.get("new_key") != state.owner  # not the owner it brought in
                if rotate.op == ROTATE and rotate.author == state.recovery and is_old:
                    found[rotate.hash] = found.get(rotate.hash, frozenset()) | frozenset(
                        h
                        for h, e in graph.entries.items()
                        if e.author == state.owner and not graph.is_above(rotate.hash, h)
                    )
        return found

    def settle(self, graph: Any, state: FakeState) -> FakeState:
        return state

    def holder(self, state: FakeState) -> tuple[str | None, str | None]:
        return state.owner, state.recovery

    def removes(self, entry: Any, holder: tuple[str | None, str | None]) -> str | None:
        return entry.body["member"] if entry.op == "kick" and entry.author == holder[0] else None

    def uses_code(self, entry: Any, holder: tuple[str | None, str | None]) -> bool:
        return entry.op == ROTATE and entry.author == holder[1]

    def is_authority(self, state: FakeState, author: str) -> bool:
        # The recovery key counts: the entries a rotate sits on must be anchored.
        return author in (state.owner, state.recovery) or author in state.managers

    def is_recovery(self, state: FakeState, author: str) -> bool:
        return author == state.recovery

    def roles_key(self, state: FakeState) -> Hashable:
        """Everything `check` reads (settings never matter to it)."""
        return (state.owner, state.managers, state.members, state.recovery, state.admitted)

    @staticmethod
    def _admit(state: FakeState, key: str, entry_hash: str) -> tuple[tuple[str, str], ...]:
        return tuple(sorted((dict(state.admitted) | {key: entry_hash}).items()))

    @staticmethod
    def _plain(state: FakeState, key: str) -> bool:
        return key in state.members and key != state.owner and key not in state.managers

    def _may_kick(self, state: FakeState, author: str, target: str) -> bool:
        if author == state.owner:
            return target != author and target in state.members
        return author in state.managers and self._plain(state, target)


class DagBuilder:
    """Builds stub-signed entries of one room with per-author sequence numbers."""

    def __init__(self) -> None:
        self.records: list[dict[str, Any]] = []
        self._seq: dict[str, int] = {}
        self._room: str | None = None

    def _body(self, author: str, op: str, parent: str | None, fields: dict[str, Any]) -> dict:
        seq = self._seq.get(author, 0) + 1
        return {"op": op, "parent": parent, "room": self._room, "seq": seq, "ts": 1, **fields}

    def _commit(self, author: str, body: dict[str, Any]) -> str:
        record = stub_record(author, body)
        self.records.append(record)
        self._seq[author] = body["seq"]
        return stub_verify(record).hash

    def create(self, owner: str, recovery: str) -> str:
        """Add the create entry; later entries carry its hash as their room."""
        self._room = self._commit(owner, self._body(owner, "create", None, {"recovery": recovery}))
        return self._room

    def add(self, author: str, op: str, parent: str, **fields: Any) -> str:
        """Add an entry under `parent`; returns its hash."""
        return self._commit(author, self._body(author, op, parent, fields))

    def add_signed(
        self, author: str, op: str, parent: str, sign: Callable[[dict], dict], **fields: Any
    ) -> str:
        """Add an entry whose `recovery_sig` is `sign(body)`, made over the finished body."""
        body = self._body(author, op, parent, fields)
        body["recovery_sig"] = sign(body)
        return self._commit(author, body)

    def grind(self, author: str, op: str, parent: str, below: str, **fields: Any) -> str:
        """Add an entry whose hash sorts below `below`, trying nonce 0, 1, ... until it does."""
        nonce = 0
        while True:
            body = self._body(author, op, parent, {**fields, "nonce": nonce})
            if stub_verify(stub_record(author, body)).hash < below:
                return self._commit(author, body)
            nonce += 1

    def verified(self) -> list[StubRecord]:
        """The records as verified records, in the order they were added."""
        return [stub_verify(r) for r in self.records]
