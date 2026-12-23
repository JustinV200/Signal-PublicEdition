"""Invite cards we received: a small file in the state folder, and how they are shown.

Part of membership/join (beside invite/ and joiner/, which both use it). A card is the
`invite_card` rpc args plus `via_room` (the room the card came through) and `received_at`. At
most 32 are kept (the oldest go), and 4 per inviter. A card is keyed by its invite and inviter,
so one person's card never replaces another's. A card is only an offer: it holds no pass until the
invitee accepts (invite/accept.py), and it stays until a join request for its room is signed or
the invite is declined.
"""

import json
import threading
from pathlib import Path
from typing import Any

from signal_rooms.identity import fingerprint
from signal_rooms.membership.join.deps import JoinDeps, JoinError
from signal_rooms.membership.join.summary import KnownPeople, known_people, label, names_from_log
from signal_rooms.owner_only import read_text, write_json_atomic

FILE_NAME = "invite_cards.json"
VERSION = 1
MAX_CARDS = 32
MAX_PER_INVITER = 4
_LOCK = threading.Lock()  # the rpc inbox thread and the routes both change the file


def _path(state_dir: Path) -> Path:
    return state_dir / FILE_NAME


def load_cards(state_dir: Path) -> list[dict[str, Any]]:
    """Every stored card, oldest first.

    Raises:
        JoinError: the file is unreadable or damaged.
    """
    try:
        data = json.loads(read_text(_path(state_dir)))
        cards = data["cards"]
        if data["v"] != VERSION or not isinstance(cards, list):
            raise ValueError("unknown version")
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise JoinError(f"Can't read the invite cards: {error}") from error
    return cards


def _save(state_dir: Path, cards: list[dict[str, Any]]) -> None:
    write_json_atomic(_path(state_dir), {"v": VERSION, "cards": cards[-MAX_CARDS:]})


def add_card(state_dir: Path, card: dict[str, Any], now: float) -> None:
    """Store `card`, replacing the same inviter's earlier card for the same invite.

    Expired cards go too. One inviter keeps at most `MAX_PER_INVITER` cards (their oldest go),
    so nobody can overwrite another inviter's card or crowd the file out.
    """
    with _LOCK:
        cards = [c for c in load_cards(state_dir) if c["expires"] > now and not _same(c, card)]
        mine = [c for c in cards if c["inviter_identity"] == card["inviter_identity"]]
        for old in mine[: max(0, len(mine) + 1 - MAX_PER_INVITER)]:
            cards.remove(old)
        _save(state_dir, [*cards, card])


def _same(card: dict[str, Any], other: dict[str, Any]) -> bool:
    return (card["invite"], card["inviter_identity"]) == (
        other["invite"],
        other["inviter_identity"],
    )


def _matches(state_dir: Path, invite: str, inviter: str | None) -> list[dict[str, Any]]:
    return [
        c
        for c in load_cards(state_dir)
        if c["invite"] == invite and inviter in (None, c["inviter_identity"])
    ]


def get_card(state_dir: Path, invite: str, inviter: str | None = None) -> dict[str, Any] | None:
    """The card for invite `invite` (from `inviter` if given), or None.

    Raises:
        JoinError: several inviters sent a card for this invite and `inviter` wasn't given.
    """
    found = _matches(state_dir, invite, inviter)
    if len(found) > 1:
        raise JoinError("More than one person sent this invite; say which inviter.")
    return found[0] if found else None


def drop_card(state_dir: Path, invite: str, inviter: str | None = None) -> bool:
    """Remove the card `get_card` would find; True if there was one."""
    with _LOCK:
        card = get_card(state_dir, invite, inviter)
        if card is not None:
            _save(state_dir, [c for c in load_cards(state_dir) if not _same(c, card)])
        return card is not None


def drop_room_cards(state_dir: Path, room_id: str) -> None:
    """Remove every inviter's card for `room_id`: a signed join request uses them all up."""
    with _LOCK:
        cards = load_cards(state_dir)
        kept = [c for c in cards if c["room"] != room_id]
        if len(kept) != len(cards):
            _save(state_dir, kept)


def _inviter(deps: JoinDeps, card: dict[str, Any], known: KnownPeople) -> dict[str, Any]:
    """The inviter as a person card: the name they use in the room the card came through."""
    key = card["inviter_identity"]
    room = deps.engine.rooms.get(card["via_room"])
    name = names_from_log(room).get(key) if room else None
    kind, words = label(key, name, deps.own_key, known)
    return {
        "key": key,
        "fingerprint": fingerprint(bytes.fromhex(key)),
        "name": name,
        "label": kind,
        "label_text": words,
    }


def describe_cards(deps: JoinDeps) -> list[dict[str, Any]]:
    """The cards still worth showing (not expired), each with its inviter as a person."""
    known = known_people(deps.engine, deps.own_key, None)
    live = [c for c in load_cards(deps.state_dir) if c["expires"] > deps.clock()]
    return [{**card, "inviter": _inviter(deps, card, known)} for card in live]
