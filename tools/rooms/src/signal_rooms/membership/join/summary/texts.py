"""The words and tables of the pre-join summary (spec 7.7 "Before you join", 7.7a modes).

Part of membership/join/summary. The tables come first, so a later unit that corrects what a mode
allows changes one of them; `payer_text` and its helpers word who pays for the room agent. The UI
adds the warning icon; the words stand alone, never colour alone.
"""

from collections.abc import Mapping, Sequence
from typing import Any

# The modes' names, as messages say them.
MODE_NAMES = {
    "full_trust": "Full trust",
    "secure": "Secure",
    "read_only_agent": "Read-only agent",
    "chat_only": "Chat only",
}

# Spec 7.7a "Shown as".
MODE_LINES = {
    "full_trust": "For people you trust and work with.",
    "secure": "Shared agent that can use tools, but no shared files.",
    "read_only_agent": "A shared assistant; nothing touches your computer.",
    "chat_only": "Just talk.",
}

ALLOW_KEYS = (
    "shared_folder",
    "room_skills",
    "room_agent",
    "requests_to_your_main",
    "code_wip_sharing",
    "intents",
)


def _allows(*on: str) -> dict[str, bool]:
    return {key: key in on for key in ALLOW_KEYS}


# D13: what each mode allows (one table; later units may correct it).
MODE_ALLOWS = {
    "full_trust": _allows(*ALLOW_KEYS),
    "secure": _allows("room_agent", "requests_to_your_main", "intents"),
    "read_only_agent": _allows("room_agent"),
    "chat_only": _allows(),
}

JOIN_REPORT_AUTOMATIC = [
    "Which Signal tools are active, and which of them are shared",
    "Your computer: OS, CPU, RAM, GPU and VRAM, disk",
    "Your Claude plan and how much usage you have left",
    "The names of your skills and MCP servers",
]
JOIN_REPORT_OPT_IN = [
    "Files",
    "Information",
    "Your own non-Signal scripts and tools",
]
IP_NOTICE = "Joining shares your IP address with members"
FULL_TRUST_WARNING = [
    "Members' agents can send requests to your main orchestrator.",
    "Approved room skills can run on your machine.",
    "Files sync to your disk.",
    "Only join if you know and trust every member.",
]
TRUST_CONFIRM_TEXT = 'Tick "I know these people" to join a Full trust room.'

# People named in the payer text before "and N more", so a large room's line stays readable.
MAX_PAYER_NAMES = 10


def _names(people: Sequence[Mapping[str, Any]]) -> str:
    """ "Sam (K7Q4-MZ2A), ..." (names are self-chosen, so each carries its fingerprint)."""
    shown = [f"{p['name'] or 'A member'} ({p['fingerprint']})" for p in people[:MAX_PAYER_NAMES]]
    more = len(people) - len(shown)
    return ", ".join(shown) + (f" and {more} more" if more else "")


_NOBODYS = "Nobody's machine: the room's agent can't run"
_ONLY_YOURS = "Only on yours. Everyone else's asks run on your machine too, if you agree to it"


def _excluded_text(
    excluded: Sequence[Mapping[str, Any]], is_you: bool, is_everyone_else: bool
) -> str:
    """The words when only an `exclude` list is set: who doesn't contribute their machine.

    `excluded` are the current members on it, `is_you` whether the joiner is too, and
    `is_everyone_else` whether every current member other than the joiner is.
    """
    if is_you and is_everyone_else:
        return _NOBODYS
    if is_you and excluded:
        return (
            f"Each asker's own machine, except {_names(excluded)} and yours: those asks run on "
            "another member's machine if they agree to it"
        )
    if is_you:
        return (
            "Each asker's own machine, except yours: your asks run on another member's machine "
            "if they agree to it"
        )
    if not excluded:
        return "Each asker's own machine"
    if is_everyone_else:  # the joiner's is the only machine left
        return (
            f"Each asker's own machine, except {_names(excluded)}, whose asks may run on yours "
            "if you agree to it"
        )
    return (
        f"Each asker's own machine, except {_names(excluded)}, whose asks run on another "
        "member's machine if they agree to it"
    )


def _asker_text(
    payer: Mapping[str, Any], members: Sequence[Mapping[str, Any]], own_key: str
) -> str:
    """Whose machine an ask runs on, given the payer's `include` and `exclude` lists.

    The joiner (`own_key`) is on the lists like anyone else, and is called "yours". With no
    `include` list they contribute too unless excluded.
    """
    include, exclude = set(payer.get("include") or ()), set(payer.get("exclude") or ())
    others = [p for p in members if p["key"] != own_key]
    if include:
        contributors = [p for p in others if p["key"] in include - exclude]
        is_yours = own_key in include - exclude
        if not contributors:
            return _ONLY_YOURS if is_yours else _NOBODYS
        return (
            f"Only on the machines of {_names(contributors)}{' and yours' if is_yours else ''}. "
            "Anyone else's asks run on one of "
            + ("these, if its owner agrees to it" if is_yours else "theirs, if they agree to it")
        )
    excluded = [p for p in others if p["key"] in exclude]
    return _excluded_text(excluded, own_key in exclude, len(excluded) == len(others))


def payer_text(
    payer: Mapping[str, Any] | None,
    member_name: str | None,
    members: Sequence[Mapping[str, Any]],
    own_key: str,
) -> str:
    """Who pays for the room agent, in words.

    `payer` is the room's setting or None, `member_name` the paying member's name, `members` the
    current members' person cards (only they are ever named) and `own_key` the joiner's key.
    """
    runs_on = (payer or {}).get("runs_on", "asker")
    if runs_on == "owner":
        return "The owner's machine"
    if runs_on == "member":
        return f"{member_name or 'A member'}'s machine"
    return _asker_text(payer or {}, members, own_key)
