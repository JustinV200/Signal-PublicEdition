"""RoomRules: the room's permission rules behind the interface the log orderer (U07) calls."""

from collections.abc import Hashable
from dataclasses import replace

from signal_rooms.log.rules.op_rule import EntryView, Hooks
from signal_rooms.log.rules.ops import OPS
from signal_rooms.log.rules.requests import ask_new_owner, close_stale_requests, drop_lost_voters
from signal_rooms.log.rules.roles import is_in_membership, is_manager, is_member, is_owner
from signal_rooms.log.rules.roles_key import roles_key
from signal_rooms.log.rules.state import RoomState

# Ops a non-member may author: joining, and the recovery key's rotate (no member signs it).
_OUTSIDER_OPS = frozenset({"join_request", "invite_accept", "rotate_owner_key", "dm_join"})
_DM_ONLY_OPS = frozenset({"dm_join", "dm_folder"})
# Everything a direct message allows: what isn't here is how nobody gets owner powers in one.
_DM_OPS = _DM_ONLY_OPS | {"create", "leave"}
_ROTATE = "rotate_owner_key"
_COMMIT = "recovery_commit"
_ROOM_SUBJECT_OPS = frozenset({"mode_change", "end", "transfer", "step_down", "recovery_commit"})
_MEMBER_SUBJECT_OPS = frozenset({"kick", "reinstate", "promote", "demote"})
_VOTE_OPS = frozenset({"approve", "deny", "override"})
_OWNER_REMOVALS = frozenset({"kick", "demote"})  # only the owner can do these to a manager
# Ops that rank first among their author's entries. A leave ranks first so a leaver's own
# concurrent entries sort after it, are re-checked after it, and fail "author isn't a member".
_FIRST_FOR_AUTHOR = frozenset({"kick", "leave"})


class RoomRules:
    """Pure rules over a RoomState; roles come only from the replayed log."""

    def __init__(self, hooks: Hooks = Hooks()) -> None:  # noqa: B008 - Hooks is frozen
        self._hooks = hooks

    def empty(self, room_id: str) -> RoomState:
        """The state before the create entry."""
        return RoomState(room_id=room_id)

    def check(self, state: RoomState, entry: EntryView) -> str | None:
        """Why `entry` isn't allowed at this place, or None when it is."""
        op = entry.body["op"]
        rule = OPS.get(op)
        if rule is None:
            return f"unknown op: {op}"
        return self._gate(state, entry, op) or rule.check(state, entry, self._hooks)

    def apply(self, state: RoomState, entry: EntryView) -> RoomState:
        """The state after `entry`; call only once `check` passed. Never mutates `state`."""
        after = OPS[entry.body["op"]].apply(state, entry)
        after = drop_lost_voters(state, ask_new_owner(state, after))
        return close_stale_requests(state, after)

    def rank(self, state: RoomState, entry: EntryView) -> tuple[int, int, int]:
        """Fork priority (spec 7.7 Forks): lower sorts first."""
        op, author = entry.body["op"], entry.author
        if op == _ROTATE:
            return (0, 0, 0)
        kick_first = 0 if op in _FIRST_FOR_AUTHOR else 1
        if op == _COMMIT:
            return (1, 0, 0 if self._is_seen(state, entry) else 1)
        if is_owner(state, author):
            return (1, 0, kick_first)
        if is_manager(state, author):
            return (2, state.managers[author], kick_first)
        return (3, 0, kick_first)

    def _is_seen(self, state: RoomState, entry: EntryView) -> bool:
        """Whether another member built on a recovery commit. A thief with the new owner's identity
        key can sign a rival one later, but nobody else builds on that."""
        graph = getattr(entry, "graph", None)
        above = graph.above(entry.hash) if graph else ()
        return any(
            is_member(state, a) for h in above if (a := graph.entries[h].author) != entry.author
        )

    def subject(self, entry: EntryView) -> str | None:
        """The thing two entries would fight over, or None when it never conflicts."""
        op, body, author = entry.body["op"], entry.body, entry.author
        if op == "setting":
            return f"setting:{body['key']}"
        if op in _ROOM_SUBJECT_OPS:
            return "room"
        if op in _MEMBER_SUBJECT_OPS:
            return f"member:{body['member']}"
        if op == "leave":
            return f"member:{author}"
        if op in ("grant", "revoke"):
            return f"grant:{body['member']}:{body['grant']}"
        if op == "manager_powers":
            return f"powers:{body['member']}"
        if op in _VOTE_OPS:  # per author, so votes by different members never conflict
            return f"vote:{body['request']}:{author}"
        if op == "opt_in":
            return f"opt_in:{author}"
        return f"device:{author}" if op == "device_rebind" else None

    def settle(self, graph, state: RoomState) -> RoomState:
        """The room's state once everything is placed: ended if its code was used twice."""
        code = (state.recovery_key or {}).get("public_key")
        is_over = code is not None and self._hooks.contested(graph, code)
        return replace(state, ended=True) if is_over else state

    def voided(self, graph, states) -> dict[str, frozenset[str]]:
        """Each use of an owner's code -> their entries it left out (log/recovery/voided.py)."""
        holders = {
            (s.owner, s.recovery_key["public_key"]) for s in states if s.owner and s.recovery_key
        }
        return self._hooks.voided(graph, sorted(holders))

    def holder(self, state: RoomState) -> tuple[str | None, str | None]:
        """The room's owner, and the public key of the owner's code."""
        return state.owner, (state.recovery_key or {}).get("public_key")

    def removes(self, entry: EntryView, holder: tuple[str | None, str | None]) -> str | None:
        """Whose authority `entry` ends: the person the owner kicks or demotes, or a leaver."""
        op = entry.body["op"]
        if op == "leave":
            return entry.author
        return entry.body["member"] if op in _OWNER_REMOVALS and entry.author == holder[0] else None

    def uses_code(self, entry: EntryView, holder: tuple[str | None, str | None]) -> bool:
        """Whether `entry` uses the owner's code: a rotate by it, or the owner's transfer,
        step-down or signed leave. Read from the entry alone; no signature is checked."""
        owner, code = holder
        if entry.body["op"] == _ROTATE:
            return entry.author == code
        return entry.author == owner and "recovery_sig" in entry.body

    def is_authority(self, state: RoomState, author: str) -> bool:
        """Whether `author` is the owner, a manager or the current recovery key in `state`.

        The recovery key counts so a rotate it signs anchors its own ancestors (U07), which
        keeps a thief's backdated entries from surviving the rotate.
        """
        return (
            is_owner(state, author) or is_manager(state, author) or self.is_recovery(state, author)
        )

    def is_recovery(self, state: RoomState, author: str) -> bool:
        """Whether `author` is the current recovery key's public key."""
        recovery = state.recovery_key
        return recovery is not None and author == recovery["public_key"]

    def roles_key(self, state: RoomState) -> Hashable:
        """Changes whenever a `check` answer could change (see roles_key.py)."""
        return roles_key(state)

    def _gate(self, state: RoomState, entry: EntryView, op: str) -> str | None:
        """Checks every op shares, in the plan's order."""
        if op == "create":
            return None
        if not state.created:
            return "the room has no create entry yet"
        if state.dm is not None and op not in _DM_OPS:
            return "not in a direct message"
        if state.dm is None and op in _DM_ONLY_OPS:
            return "only in a direct message"
        if state.ended and op != _ROTATE:
            return "the room has ended"
        author = entry.author
        if op not in _OUTSIDER_OPS:
            if not is_member(state, author):
                return "author isn't a member"
            if not is_in_membership(state, entry, author):
                return "entry doesn't build on the author's admission"
        if state.recovery_pending and is_owner(state, author) and op != "recovery_commit":
            return "the new owner must commit a recovery key first"
        return None
