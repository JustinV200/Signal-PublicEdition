"""What else an action changes, in words: the lines a preview shows and a signed action returns.

Part of membership/admin. `membership/entry_judge.py` finds the changes. People are named with
their fingerprint, since names are self-chosen and two members can share one. A setting's value is
never shown: it is text a member typed.
"""

from collections.abc import Callable, Iterable, Mapping

from signal_rooms.identity import fingerprint
from signal_rooms.membership.entry_judge import Change, Fact, tier

MODE_NAMES = {
    "full_trust": "Full trust",
    "secure": "Secure",
    "read_only_agent": "Read-only agent",
    "chat_only": "Chat only",
}
MAX_CHANGE_LINES = 20  # more only when that many are about people
PREFIX = "This also changes: "
# Facts about one person, which say nothing new once that person is in or out.
_PERSON_KINDS = frozenset(
    {"kicked", "manager", "powers", "grant", "member_mode", "epoch", "cutoff", "endpoint"}
)

Words = Callable[[Change, Callable[[str], str]], str]
WORDS: dict[str, Words] = {
    "owner": lambda c, who: f"the owner is {who(c.got)}" if c.got else "nobody owns the room",
    "ended": lambda c, who: "the room has ended" if c.got else "the room is open again",
    "member": lambda c, who: f"{who(c.fact[1])} is {'back in' if c.got else 'out of'} the room",
    "kicked": lambda c, who: f"{who(c.fact[1])} is {'' if c.got else 'no longer '}kicked",
    "recovery": lambda c, who: "which recovery code is the room's current one",
    "mode": lambda c, who: f"the room's mode is {MODE_NAMES[c.got]}",
    "setting": lambda c, who: f"the room's {c.fact[1]} goes back to an earlier value",
    "manager": lambda c, who: f"{who(c.fact[1])} is {'' if c.got else 'no longer '}a manager",
    "powers": lambda c, who: f"what {who(c.fact[1])} may do as a manager",
    "grant": lambda c, who: (
        f"{who(c.fact[1])} {'has' if c.got else 'loses'} the {c.fact[2]} permission"
    ),
    "member_mode": lambda c, who: f"{who(c.fact[1])} runs at {MODE_NAMES[c.got]}",
    "epoch": lambda c, who: f"which messages and files of {who(c.fact[1])} count",
    "cutoff": lambda c, who: f"which messages and files of {who(c.fact[1])} count",
    "code": lambda c, who: f"a join code {'works again' if c.got else 'stops working'}",
    "invite": lambda c, who: f"an invite {'works again' if c.got else 'stops working'}",
    "request": lambda c, who: "an open join request",
    "approval": lambda c, who: "the votes on an open join request",
    "endpoint": lambda c, who: f"the device {who(c.fact[1])} uses",
    "order": lambda c, who: "who takes over the room next",
    "clear": lambda c, who: f"a clear of the room {'counts again' if c.got else 'is undone'}",
}


def person_label(key: str, names: Mapping[str, str]) -> str:
    """The name `key` chose with its fingerprint, or just the fingerprint."""
    mark = fingerprint(bytes.fromhex(key))
    return f"{name} ({mark})" if (name := names.get(key)) else mark


def _is_news(change: Change, moved: set[str]) -> bool:
    """False for a fact that follows from its person being in or out of the room."""
    fact: Fact = change.fact
    return not (fact[0] in _PERSON_KINDS and fact[1] in moved)


def change_lines(changes: Iterable[Change], names: Mapping[str, str]) -> list[str]:
    """One line per change, the most serious first; [] when nothing else changes.

    Past MAX_CHANGE_LINES the rest are only counted, but never a change to who is in, kicked or
    owner, to the recovery code or to the room having ended.
    """
    changes = sorted(changes, key=lambda c: tier(c.fact))
    moved = {c.fact[1] for c in changes if c.fact[0] == "member"}
    entries = sum(c.fact[0] == "entry" for c in changes)
    said: dict[str, int] = {}  # line -> its tier; a line said twice counts once
    for c in changes:
        if c.fact[0] != "entry" and _is_news(c, moved):
            line = PREFIX + WORDS[c.fact[0]](c, lambda key: person_label(key, names)) + "."
            said.setdefault(line, tier(c.fact))
    lines = list(said)
    if entries:
        lines.append(f"{PREFIX}{entries} earlier log entries stop counting.")
    if len(lines) > MAX_CHANGE_LINES:
        worst = sum(level == 0 for level in said.values())
        keep = max(worst, MAX_CHANGE_LINES - 1)
        more = len(lines) - keep
        lines = [
            *lines[:keep],
            *([f"And {more} more change{'s' if more > 1 else ''}."] if more else []),
        ]
    return lines
