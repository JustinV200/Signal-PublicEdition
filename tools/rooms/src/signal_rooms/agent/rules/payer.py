"""Who may run an ask: the room's payer setting, and whether this machine has consented.

Part of agent/rules/. Pure. The log only checks the setting's shape, and people leave, owner keys
are replaced and a modified client can sign any key, so every key in it is compared with the
current members here.
"""

from dataclasses import dataclass

from signal_rooms.content import LogView
from signal_rooms.log import LogStore
from signal_rooms.log.rules import MODE_LEVELS, RoomState, effective_mode

# Running an ask, or asking one, needs at least this mode.
AGENT_MODE = "read_only_agent"


@dataclass(frozen=True)
class Payer:
    """The payer setting: `runs_on` is asker, owner or member."""

    runs_on: str
    member: str | None
    include: frozenset[str]
    exclude: frozenset[str]


_DEFAULT = Payer("asker", None, frozenset(), frozenset())


def is_able(state: RoomState, key: str) -> bool:
    """Whether `key` is a current member who can use the room agent."""
    mode = effective_mode(state, key)
    return mode is not None and MODE_LEVELS[mode] >= MODE_LEVELS[AGENT_MODE]


def current_payer(state: RoomState) -> Payer:
    """The setting in force; never set means the asker pays, with empty lists."""
    value = state.settings.get("payer")
    if value is None:
        return _DEFAULT
    return Payer(
        value["runs_on"], value["member"], frozenset(value["include"]), frozenset(value["exclude"])
    )


def allowed_runners(state: RoomState, asker: str) -> tuple[str, ...]:
    """The members who may run `asker`'s asks, sorted. Every one of them is able."""
    payer = current_payer(state)
    if payer.runs_on == "member":
        if payer.member == state.owner or payer.member in state.managers:
            return (payer.member,) if is_able(state, payer.member) else ()
        payer = _DEFAULT  # the named member lost the role: back to the asker
    if payer.runs_on == "owner":
        return (state.owner,) if is_able(state, state.owner) else ()
    # An empty *stored* list means everyone; a list whose people all left means nobody.
    chosen = payer.include or state.members.keys()
    contributors = {k for k in chosen if is_able(state, k)} - payer.exclude
    if asker in contributors:
        return (asker,)
    return tuple(sorted(contributors))


def consents(contribute: bool | None, signed_payer: bool) -> bool:
    """Whether this machine runs other members' asks: the owner's choice, else they signed the
    payer setting themselves."""
    return contribute if contribute is not None else signed_payer


def signed_payer(view: LogView, log: LogStore, own_key: str) -> bool:
    """Whether the last placed payer setting is ours, from this membership. The caller holds the
    room's lock."""

    def is_payer(entry_hash: str) -> bool:
        record = log.get(entry_hash)
        return (
            record is not None and record.body["op"] == "setting" and record.body["key"] == "payer"
        )

    entry = view.latest(is_payer)
    state = view.current()
    if entry is None or own_key not in state.members:
        return False
    # Placed after what admitted us, so a signature from before a rejoin doesn't count.
    return log.get(entry).author == own_key and view.placed_by(entry, state.admitted[own_key])
