"""What every join action needs (identity, folders, sync engine, pairing host), and its errors.

Part of membership/join. Built per call from the daemon context, so a worker or a route never
holds stale parts. `JoinError` carries words for the person.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_rooms.identity import LoadedIdentity, load_profile
from signal_rooms.paths import rooms_home
from signal_rooms.sync import OpenRoom, SyncEngine


class JoinError(ValueError):
    """A join step was refused; the message is words for the user."""


@dataclass(frozen=True)
class JoinDeps:
    """The install's identity, folders, sync engine, pairing host and a clock."""

    identity: LoadedIdentity
    state_dir: Path
    rooms_home: Path
    engine: SyncEngine
    host: Any  # a pairing.PairHost (duck-typed so tests may hand in a fake)
    clock: Callable[[], float] = time.time

    @property
    def own_key(self) -> str:
        """Our identity public key (64 hex)."""
        return self.identity.identity_public_key


def join_deps(context: Any) -> JoinDeps:
    """The deps from a daemon context (duck-typed: identity, state_dir, component(...))."""
    return JoinDeps(
        context.identity,
        context.state_dir,
        rooms_home(),
        context.component("sync"),
        context.component("pairing"),
    )


def own_name(deps: JoinDeps) -> str:
    """Our display name, the one other members see."""
    return load_profile(deps.state_dir).display_name


def open_room(deps: JoinDeps, room_id: str) -> OpenRoom:
    """The open room, or JoinError "No such room."."""
    room = deps.engine.rooms.get(room_id)
    if room is None:
        raise JoinError("No such room.")
    return room


def refuse_if_member(deps: JoinDeps, room_id: str) -> None:
    """JoinError when the log already counts our key in: asking again would only be refused.

    The words differ: a membership bound to this device, or a request of ours that was admitted,
    means we are in (maybe unsynced here); otherwise another device of ours holds the membership.
    """
    room = deps.engine.rooms.get(room_id)
    if room is None:
        return
    with room.lock:
        state = room.view.current()
    if deps.own_key not in state.members:
        return
    is_here = state.endpoints.get(deps.own_key) == deps.engine.own_node  # e.g. reinstated here
    is_ours = is_here or any(
        r.joiner == deps.own_key and r.status == "admitted" for r in state.requests.values()
    )
    raise JoinError(
        "You're already a member of this room."
        if is_ours
        else "You're already in this room on another device."
    )


_LOCKS: dict[str, Any] = {}


def join_lock(room_id: str) -> Any:
    """The room's join lock (re-entrant): hold it while judging a join and writing the result.

    The routes and the join worker run on different threads; without it a decline and an advance
    could each judge the same log and then write opposite records.
    """
    return _LOCKS.setdefault(room_id, threading.RLock())
