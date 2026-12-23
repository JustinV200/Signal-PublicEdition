"""What the move order works with: the listing, and everything it does to a PC as Protocols.

The order (departure.py, arrival.py, override.py) only calls these, so the randomized test can
run it over in-memory PCs.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Protocol

from signal_fleet.move.phases import Arrival, Departure
from signal_fleet.move.repo_shapes import Note, RepoInfo, Roots
from signal_fleet.move.was_on import WasOn


@dataclass(frozen=True)
class Entry:
    """One file that goes. `rel` always uses "/"."""

    part: str
    rel: str
    size: int
    mtime_ns: int
    run_bit: bool

    @property
    def key(self) -> str:
        """The file's name on the wire and in staging."""
        name = f"{self.part}\0{self.rel}"
        return hashlib.sha256(name.encode("utf-8", "surrogatepass")).hexdigest()


@dataclass(frozen=True)
class Listing:
    """Everything the old PC has to send, at one moment."""

    entries: tuple[Entry, ...]
    repos: tuple[RepoInfo, ...]
    roots: Roots
    notes: tuple[Note, ...]  # not in the digest: sizes keep changing

    def digest(self) -> str:
        """SHA-256 over the canonical JSON of all but the notes, in any order of entries."""
        body = asdict(self)
        del body["notes"]
        body["entries"] = sorted(body["entries"], key=lambda e: (e["part"], e["rel"]))
        text = json.dumps(body, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class OldInfo:
    """What the old PC says about itself when it starts a move."""

    name: str
    peer_id: str
    platform: str
    head: str


@dataclass(frozen=True)
class PeerChoice:
    """The new PC the owner picked, and what the old PC tells it."""

    name: str
    peer_id: str
    me: OldInfo


class BothOps(Protocol):
    """What the order does on either PC. `state` is that side's Departure or Arrival."""

    def load(self): ...
    def save(self, state) -> None: ...
    def clear(self) -> None: ...
    def set_away(self, state: str | None, other: str) -> None:
        """Write away.json as `state`, or delete it for None."""

    def what_is_on(self) -> WasOn:
        """Read only."""

    def turn_off(self) -> None:
        """Turn Signal off, prove it and keep the locks. Repeatable.

        Raises:
            StillRunning: names what's left.
        """

    def turn_on(
        self, was_on: WasOn, held: tuple[str, ...] = (), also: tuple[str, ...] = ()
    ) -> None:
        """Release the locks, restore `was_on` and turn on the `also` tools. Repeatable.

        `held` and `also` are tool ids. Held tools stay off; `also` is what the other PC had on,
        turned on as far as it is set up here.
        """

    def has_identity(self) -> bool:
        """Whether tools/rooms/.state/identity.json is there."""


class OldOps(BothOps, Protocol):
    """The old PC."""

    def load(self) -> Departure | None: ...
    def collect(self) -> Listing: ...
    def identity_is_moved(self) -> bool: ...
    def let_go_of_jobs(self) -> None:
        """Write tools/jobhunt/.state/runner.json as {"v":1,"machine":null} (machine/, T4a).

        Raises:
            FleetError: it can't be written. The move stops, still undoable.
        """

    def jobs_let_go(self) -> bool:
        """Read only: whether runner.json says this PC let go."""

    def hand_over(self) -> None:
        """Rename the identity (machine/handover.py)."""

    def take_back(self) -> None:
        """Hold the rooms and give the identity its name back. Repeatable."""

    def confirm_changing(self, names: list[str]) -> bool: ...
    def confirm_handover(self) -> bool: ...
    def after_handover(self) -> None:
        """Let the locks go, record the handover in backup, drop temp refs. Repeatable."""


class NewOps(BothOps, Protocol):
    """The new PC."""

    def load(self) -> Arrival | None: ...
    def missing(self, listing: Listing) -> list[str]:
        """Keep the listing and return the keys of the files staging hasn't."""

    def prepare(self, listing: Listing) -> list[str]:
        """Do everything that can fail; return the lasting problems in words."""

    def held_tools(self) -> tuple[str, ...]:
        """After prepare: the tools with a config left behind."""

    def clear_job_claim(self) -> None:
        """Delete tools/jobhunt/.state/runner.json; missing is fine."""

    def moved_to(self) -> str | None:
        """The peer_name of a finished departure.json here, or None."""

    def place(self) -> None: ...
    def activate_identity(self) -> None: ...
    def write_checklist(self) -> None: ...
    def forget_departure(self) -> None:
        """Remove a departure.json left by an earlier move away from this PC."""

    def drop_staged(self) -> None: ...


class Peer(Protocol):
    """The old side's view of the new one. Every call can raise LinkLost or PeerRefused."""

    def start(self, departure: Departure, info: OldInfo) -> str:
        """Begin or rejoin a move; returns the new PC's phase."""

    def send_listing(self, listing: Listing) -> list[str]:
        """Returns the keys the new PC lacks."""

    def send_files(self, listing: Listing, keys: list[str]) -> list[str]:
        """Send those files and every git bundle; returns what arrived damaged."""

    def send_secrets(self) -> None: ...
    def ready(self, digest: str) -> list[str]:
        """Returns why the new PC can't take over; empty when it's ready."""

    def release(self, migration: str) -> None: ...
    def cancel(self, migration: str) -> bool:
        """True when the new PC dropped the move (or never had it)."""
