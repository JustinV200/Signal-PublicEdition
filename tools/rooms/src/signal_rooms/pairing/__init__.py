"""signal_rooms.pairing: join codes and the PAKE pairing between a joiner and a room's host."""

from signal_rooms.pairing.code import (
    DEFAULT_EXPIRY_S,
    EXPIRY_PRESETS_S,
    JoinCode,
    new_code,
    parse_code,
)
from signal_rooms.pairing.errors import PairingError
from signal_rooms.pairing.host import PairHost
from signal_rooms.pairing.joiner import Joiner, JoinOptions, join_with_code
from signal_rooms.pairing.keys import public_hash
from signal_rooms.pairing.payload import JoinPass, Offer, Paired, verify_create

__all__ = [
    "DEFAULT_EXPIRY_S",
    "EXPIRY_PRESETS_S",
    "JoinCode",
    "JoinOptions",
    "JoinPass",
    "Joiner",
    "Offer",
    "Paired",
    "PairHost",
    "PairingError",
    "join_with_code",
    "new_code",
    "parse_code",
    "public_hash",
    "verify_create",
]
