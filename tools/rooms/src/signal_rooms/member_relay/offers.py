"""The offers other members sent us, by room and by the sender's key.

Part of member_relay/. Kept in `<state_dir>/member_relay_offers.json`, owner-only, because it
holds members' addresses. The rpc handler runs on the inbox thread under the room's lock, so it
only touches memory; the worker saves later.
"""

import json
import logging
import threading
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any

from signal_rooms.member_relay.config import MemberRelayError
from signal_rooms.member_relay.offer import Offer, parse_offer
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.sync import Sender

logger = logging.getLogger(__name__)

OFFERS_FILE = "member_relay_offers.json"
OFFERS_VERSION = 1
MAX_OFFERS_PER_ROOM = 4


class OfferBook:
    """Thread-safe store of `(room id, member key) -> Offer`."""

    def __init__(self, state_dir: Path, allow_loopback: bool) -> None:
        self._path = state_dir / OFFERS_FILE
        self._allow_loopback = allow_loopback
        self._lock = threading.Lock()
        self._offers: dict[tuple[str, str], Offer] = {}
        self._dirty = False
        self._load()

    def handle(self, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        """The `relay_offer` rpc: `{"offer": {...}}` stores, `{"offer": null}` forgets.

        It is filed under the key the link proved; nothing in `args` can name another.

        Raises:
            ValueError: bad args (the router sends the words back).
        """
        if set(args) != {"offer"} or sender.key is None or sender.room_id is None:
            raise ValueError("relay_offer takes one offer")
        value = args["offer"]
        offer = None if value is None else parse_offer(value, self._allow_loopback)
        slot = (sender.room_id, sender.key)
        with self._lock:
            if self._offers.get(slot) != offer:
                self._dirty = True
                if offer is None:
                    del self._offers[slot]
                else:
                    self._offers[slot] = offer
        return {}

    def current(self, room_id: str, member_keys: Iterable[str]) -> dict[str, Offer]:
        """The room's offers from these keys only, at most 4, in the order of `member_keys`."""
        with self._lock:
            keys = [k for k in member_keys if (room_id, k) in self._offers]
            return {key: self._offers[room_id, key] for key in keys[:MAX_OFFERS_PER_ROOM]}

    def keep(self, room_id: str, member_keys: Collection[str]) -> None:
        """Drop the room's offers (addresses included) from anyone not in `member_keys`."""
        with self._lock:
            for slot in [s for s in self._offers if s[0] == room_id and s[1] not in member_keys]:
                del self._offers[slot]
                self._dirty = True

    def save_if_dirty(self) -> None:
        """Write the file when something changed since the last save.

        Raises:
            OSError: it couldn't be written (it stays dirty).
        """
        with self._lock:
            if not self._dirty:
                return
            rooms: dict[str, dict[str, Any]] = {}
            for (room_id, key), offer in self._offers.items():
                rooms.setdefault(room_id, {})[key] = offer.to_json()
            write_json_atomic(self._path, {"v": OFFERS_VERSION, "offers": rooms})
            self._dirty = False

    def _load(self) -> None:
        """Read the file; an invalid one is logged and ignored (members send offers again)."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if data["v"] != OFFERS_VERSION:
                raise ValueError("unknown version")
            self._offers = {
                (room_id, key): parse_offer(value, self._allow_loopback)
                for room_id, members in data["offers"].items()
                for key, value in members.items()
            }
        except FileNotFoundError:
            return
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            MemberRelayError,
        ) as error:
            logger.warning("member relay: ignoring %s: %s", OFFERS_FILE, type(error).__name__)
