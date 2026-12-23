"""People: the daemon's Person, and the names to show for member keys.

Part of rooms/shapes.
"""

from collections import Counter
from typing import Any, NamedTuple

from signal_console.rooms.shapes.fields import (
    MODES,
    NAME_CHARS,
    flag_or_none,
    hex_or_none,
    is_on,
    iso_or_none,
    kept,
    line,
    obj,
    one_of,
    rows,
    text_or_none,
)
from signal_console.rooms.shapes.told import MayBeEmpty

ROLES = ("owner", "manager", "member")
LABELS = ("you", "known", "different_key", "new")
KEY_SHORT_CHARS = 9  # two fingerprint groups and the dash between them
UNKNOWN_NAME = "someone"
GRANTS = ("invite", "approve_joins", "settings", "shared_files")
POWERS = ("invite", "shared_files", "clear")


class Named(NamedTuple):
    """How to show one member: their name (the short key without one) and their key.

    `key_short` and `key_full` are "" when not known.
    """

    name: str
    key_short: str
    key_full: str


def key_short(fingerprint: object) -> str:
    """The first two groups of a fingerprint, `7F3A 91C2`."""
    return line(fingerprint, NAME_CHARS)[:KEY_SHORT_CHARS].replace("-", " ")


def role_of(value: object) -> str | None:
    """A role; None when it can't be read. Never a guess: `member` would be a claim."""
    return one_of(value, ROLES, None)


def person(raw: object, *, with_role: bool = True) -> dict[str, Any] | None:
    """The page's Person, or None without a usable key.

    `with_role=False` is for people who have no role here (an inviter); their role is None.
    `raw` must carry the full fingerprint: a short one would be shown as the whole key.
    """
    source = obj(raw)
    key = hex_or_none(source.get("key"))
    if key is None:
        return None
    return {
        "key": key,
        "keyShort": key_short(source.get("fingerprint")),
        "keyFull": line(source.get("fingerprint"), NAME_CHARS),
        "name": text_or_none(source.get("name"), NAME_CHARS),
        "role": role_of(source.get("role")) if with_role else None,
        "label": one_of(source.get("label"), LABELS, None),
        "labelText": line(source.get("label_text")),
    }


def person_told(shown: dict[str, Any]) -> dict[str, Any]:
    """What a Person tells, in the daemon's fields (for `is_told`)."""
    return {
        "key": shown["key"],
        "fingerprint": shown["keyFull"],
        "name": MayBeEmpty(shown["name"]),  # the page shows the short key instead
        "role": shown["role"],
        "label": shown["label"],  # with its words: they can warn of a look-alike
        "label_text": shown["labelText"],
    }


def people(value: object, *, with_role: bool = True) -> list[dict[str, Any]]:
    """`person` for each row of a list, without the unusable ones."""
    return [built for row in rows(value) if (built := person(row, with_role=with_role))]


def _add_name(row: dict, found: dict[str, Named]) -> None:
    """Put one member row in `found`. A later row wins, but never forgets a key it lacks."""
    key = hex_or_none(row.get("key"))
    fingerprint = line(row.get("fingerprint"), NAME_CHARS)
    before = found.get(key) if key else None
    short = key_short(fingerprint) or (before.key_short if before else "")
    name = line(row.get("name"), NAME_CHARS) or short
    if not key or not name:
        return
    # A reply may send the short fingerprint only (/presence/view): that isn't the full key.
    full = fingerprint if len(fingerprint) > KEY_SHORT_CHARS else ""
    found[key] = Named(name, short, full or (before.key_full if before else ""))


def _told_apart(found: dict[str, Named]) -> dict[str, Named]:
    """Members who share a short key show their full one instead, or none when it isn't known."""
    uses = Counter(who.key_short for who in found.values() if who.key_short)
    return {
        key: who._replace(key_short=who.key_full) if uses[who.key_short] > 1 else who
        for key, who in found.items()
    }


def names_of(*replies: object) -> dict[str, Named]:
    """Key -> Named for the members and the kicked of one or more /admin/view-like replies.

    A later reply wins. Someone without a name is named by their short key.
    """
    found: dict[str, Named] = {}
    for reply in replies:
        view = obj(reply)
        for row in rows(view.get("members")) + rows(view.get("kicked")):
            _add_name(row, found)
    return _told_apart(found)


def named(key: object, names: dict[str, Named]) -> dict[str, str]:
    """`{key, name, keyShort, keyFull}`; `someone` without keys for a key we don't know."""
    checked = hex_or_none(key) or ""
    who = names.get(checked) or Named(UNKNOWN_NAME, "", "")
    return {"key": checked, "name": who.name, "keyShort": who.key_short, "keyFull": who.key_full}


def maybe_named(key: object, names: dict[str, Named]) -> dict[str, str] | None:
    """`named`, or None when there is no key."""
    return named(key, names) if hex_or_none(key) else None


def _known(value: object, choices: tuple[str, ...]) -> list[str]:
    """The choices that `value` holds; anything we don't know gives nothing."""
    # TODO(U41b): an unknown grant or power makes a member look less able than they are.
    # MembersPart's `unchecked` names are fixed by the contract, so saying so needs a new one.
    return [choice for choice in choices if isinstance(value, list) and choice in value]


def member(raw: object, own_key: str, presence: object = None) -> dict[str, Any] | None:
    """Member from an /admin/view member row and the /presence/view reply (None: unreadable)."""
    built = person(raw)
    if built is None:
        return None
    source = obj(raw)
    seen = next((r for r in rows(obj(presence).get("members")) if r.get("key") == built["key"]), {})
    opted_in = is_on(source.get("opted_in"))
    return {
        **built,
        "you": built["key"] == own_key,
        "online": flag_or_none(seen.get("online")),
        "lastSeen": iso_or_none(seen.get("last_seen")),
        "grants": _known(source.get("grants"), GRANTS),
        "powers": _known(source.get("powers"), POWERS),
        "mode": one_of(source.get("mode"), MODES, None),  # None: couldn't read it
        "optedIn": opted_in,
        "optInText": None if opted_in else text_or_none(source.get("opt_in_text")),
    }


def _room_ref(raw: dict) -> dict[str, str] | None:
    key = hex_or_none(raw.get("id"))
    return {"id": key, "name": line(raw.get("name"), NAME_CHARS)} if key else None


def known_person(raw: object) -> dict[str, Any] | None:
    """KnownPerson from /join/invite/people, which names one `via_room`."""
    built = person(raw, with_role=False)
    if built is None:
        return None
    source = obj(raw)
    via = [{"id": source.get("via_room"), "name": source.get("via_room_name")}]
    return {
        **built,
        "online": flag_or_none(source.get("online")),
        "lastSeen": iso_or_none(source.get("last_seen")),
        "rooms": kept(source.get("rooms", via), _room_ref),
    }
