"""The replayed state of one room: who is owner, manager and member, and what is pending.

This is the only place roles live (spec 7.7: roles come from the log, never from a peer's claim).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

# Higher means more capable (and riskier); a mode down is a lower level.
# "chat_folder" is a direct message with its folder on: worked out (roles.effective_mode), never
# signed, and every level check treats it as chat only.
MODE_LEVELS = {"chat_only": 0, "read_only_agent": 1, "secure": 2, "full_trust": 3, "chat_folder": 0}

STATUS_PENDING = "pending"
STATUS_ADMITTED = "admitted"
STATUS_DENIED = "denied"

# Why the rules closed a request nobody denied (requests.py): its joiner sent a newer one, or
# became a member without it.
CLOSED_BY_REQUEST = "newer_request"
CLOSED_BY_MEMBERSHIP = "membership"


@dataclass(frozen=True)
class Cutoff:
    """What we keep of a kicked, departed or rotated-out key.

    `last_aseq` and `last_item` are the last items accepted from it; `mode` is its own mode when
    it was cut off (lowered by any later room mode down), which caps what a reinstate gives back.
    `mode` is left out of equality: two cut-offs are the same one whatever it has been capped to,
    which is how the content rules spot a new cut-off (content/log_view.py).
    """

    entry: str
    last_aseq: int | None
    last_item: str | None
    mode: str = field(compare=False)


@dataclass(frozen=True)
class Code:
    """A join code made by `author` (by its code_create entry); `expires` is a unix time."""

    author: str
    code: str
    expires: int
    pass_key: str  # public key its join passes must verify under (log/rules/join_pass.py)
    revoked: bool = False


@dataclass(frozen=True)
class Invite:
    """An invite by name from `author` to `invitee`."""

    author: str
    invitee: str
    expires: int
    pass_key: str


@dataclass(frozen=True)
class JoinRequest:
    """A pending join. `voters`: whose yes it needs (ops/admission.py); all must approve."""

    joiner: str
    endpoint: str
    voters: frozenset[str]
    mode: str  # what the joiner confirmed; they are admitted at no more than this
    seq: int  # the joiner's own number for it: what they signed before it is from before it
    approvals: frozenset[str] = frozenset()
    status: str = STATUS_PENDING
    closed_by: str | None = None  # CLOSED_BY_*: denied by the rules (requests.py), not by a vote


@dataclass(frozen=True)
class DmState:
    """What makes a room a direct message: the one other person, and the folder's two yeses."""

    partner: str  # the create entry's dm_with
    node: str  # the create entry's dm_node
    yes: frozenset[str] = frozenset()  # who said yes to the folder
    off: str = ""  # the last dm_folder off


@dataclass(frozen=True)
class RoomState:
    """Everything the rules know about a room at one place in the replayed log.

    Frozen, and the mappings are never mutated: every apply builds new dicts and returns a new
    state, so a state can be kept as a snapshot at any place in the order.
    """

    room_id: str
    created: bool = False
    owner: str | None = None
    members: Mapping[str, int] = field(default_factory=dict)  # key -> standing (lower = older)
    managers: Mapping[str, int] = field(default_factory=dict)  # key -> promotion index
    powers: Mapping[str, frozenset[str]] = field(default_factory=dict)  # manager -> powers
    grants: Mapping[str, frozenset[str]] = field(default_factory=dict)  # plain member -> grants
    mode: str = "chat_only"
    member_modes: Mapping[str, str] = field(default_factory=dict)
    lowered: str | None = None  # hash of the last mode change down: older opt-ins are over
    settings: Mapping[str, Any] = field(default_factory=dict)
    codes: Mapping[str, Code] = field(default_factory=dict)  # by code_create hash
    invites: Mapping[str, Invite] = field(default_factory=dict)  # by invite hash
    requests: Mapping[str, JoinRequest] = field(default_factory=dict)  # by request hash
    kicked: frozenset[str] = frozenset()
    # Kicked or rotated-out key -> last cut-off; kept after re-admission for the content rules.
    cutoffs: Mapping[str, Cutoff] = field(default_factory=dict)
    # Member -> hash of the entry that admitted it (a re-admitted key's entries must include it).
    admitted: Mapping[str, str] = field(default_factory=dict)
    endpoints: Mapping[str, str] = field(default_factory=dict)  # one bound node per identity
    recovery_key: Mapping[str, Any] | None = None
    recovery_pending: bool = False  # a new owner must commit a fresh recovery key first
    # Hash of the last create/transfer/step_down/owner leave/rotate; recovery checks need it
    # (U09: "a rotate's parent no earlier than this" is `entry.saw(state.owner_epoch)`).
    owner_epoch: str | None = None
    counter: int = 0  # next standing / promotion index (one counter for both)
    ended: bool = False
    dm: DmState | None = None  # set for a direct message, never for an ordinary room
