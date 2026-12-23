"""Is this person known to you? Labels for the pre-join summary (spec 7.7).

Part of membership/join/summary. "Known" means a member of a room you are already in; the name
you know them by is the one they gave in that room. A name that matches someone you know but
comes with a different key gets the different-key warning. Names are compared tidied
(`_tidy`), so invisible characters or extra spaces don't make a look-alike read as a stranger.
"""

import unicodedata
from dataclasses import dataclass, field

from signal_rooms.membership.join.summary.names import names_from_log, room_name
from signal_rooms.sync import SyncEngine

# Control, format, unassigned and private-use characters show nothing.
_UNSEEN_CATEGORIES = ("Cc", "Cf", "Cn", "Co")
# Characters in other categories that also show nothing: Hangul fillers, the grapheme joiner,
# Khmer vowels and the blank Braille pattern.
_UNSEEN_CHARS = frozenset("\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0")


def _is_unseen(char: str) -> bool:
    return (
        unicodedata.category(char) in _UNSEEN_CATEGORIES
        or char in _UNSEEN_CHARS
        or "VARIATION SELECTOR" in unicodedata.name(char, "")
    )


def _tidy(name: str | None) -> str:
    """`name` as it is compared: NFKC, nothing unseen, single spaces, casefolded ("" if none)."""
    normal = unicodedata.normalize("NFKC", name or "")
    seen = "".join(c for c in normal if c.isspace() or not _is_unseen(c))
    return " ".join(unicodedata.normalize("NFKC", seen).split()).casefold()


@dataclass
class KnownPeople:
    """People from our other rooms: key -> (room name, name there), and name -> keys."""

    by_key: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    by_name: dict[str, set[str]] = field(default_factory=dict)  # keyed by tidied name

    def add_name(self, name: str | None, key: str) -> None:
        """Remember that `key` goes by `name` (nothing to remember if it shows nothing)."""
        if tidied := _tidy(name):
            self.by_name.setdefault(tidied, set()).add(key)


def known_people(engine: SyncEngine, own_key: str, exclude_room: str | None) -> KnownPeople:
    """Everyone in the rooms we are a member of, except `exclude_room` (first room by name)."""
    rooms = [
        (room_name(room), room)
        for room in engine.rooms.all()
        if room.room_id != exclude_room and room.own_status() == "member"
    ]
    known = KnownPeople()
    for name_of_room, room in sorted(rooms, key=lambda pair: pair[0].casefold()):
        names = names_from_log(room)
        with room.lock:
            members = list(room.view.current().members)
        for key in members:
            if key == own_key:
                continue
            known.by_key.setdefault(key, (name_of_room, names.get(key)))
            known.add_name(names.get(key), key)
    return known


def label(key: str, name: str | None, own_key: str, known: KnownPeople) -> tuple[str, str]:
    """(label, words): `you`, `known`, `different_key` or `new`, checked in that order."""
    if key == own_key:
        return "you", "you"
    if key in known.by_key:
        shared_room, known_as = known.by_key[key]
        text = f"known: you share {shared_room}"
        return "known", f"{text} (as {known_as})" if _tidy(known_as) else text
    if known.by_name.get(_tidy(name)):
        return "different_key", f"Not the {name} you know: different key"
    return "new", "new to you"
