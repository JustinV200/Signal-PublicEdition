"""The move order: what each PC does, in which order, and what it saves.

Public API of signal_fleet.move; other packages import from here.
"""

from signal_fleet.move.arrival import Arriving
from signal_fleet.move.departure import cancel_departure, depart
from signal_fleet.move.ops import (
    BothOps,
    Entry,
    Listing,
    NewOps,
    OldInfo,
    OldOps,
    Peer,
    PeerChoice,
)
from signal_fleet.move.override import OATH, Oath, finish_alone, take_back
from signal_fleet.move.phases import NEW, OLD, Arrival, Departure
from signal_fleet.move.repo_shapes import Branch, Checkout, Note, Remote, RepoInfo, Roots, Stash
from signal_fleet.move.was_on import WasOn

__all__ = [
    "NEW",
    "OATH",
    "OLD",
    "Arrival",
    "Arriving",
    "BothOps",
    "Branch",
    "Checkout",
    "Note",
    "Remote",
    "Stash",
    "Departure",
    "Entry",
    "Listing",
    "NewOps",
    "Oath",
    "OldInfo",
    "OldOps",
    "Peer",
    "PeerChoice",
    "RepoInfo",
    "Roots",
    "WasOn",
    "cancel_departure",
    "depart",
    "finish_alone",
    "take_back",
]
