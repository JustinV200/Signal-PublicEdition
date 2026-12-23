"""What every admin action needs (identity, folders, the sync engine) and the one signing call.

Part of membership/admin. `sign` is the only way an admin action reaches the log: it goes through
the shared entry signer, so parent, seq and the trial replay are done in one place.
"""

import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.identity import LoadedIdentity
from signal_rooms.membership.admin.change_words import change_lines
from signal_rooms.membership.entry_signer import Draft, EntryRefused, append_draft
from signal_rooms.paths import rooms_home
from signal_rooms.sync import OpenRoom, SyncEngine

log = logging.getLogger(__name__)

# Ops the console confirms with a dialog first (the daemon can't see the dialog; U14-2's preview
# tells the console which ops need it).
HIGH_POWER_OPS = frozenset(
    {"kick", "promote", "demote", "transfer", "rotate_owner_key", "end", "mode_change"}
)
LOST_CODE_TEXT = (
    "Without your recovery code you can't leave, step down or transfer ownership. "
    "You can still end the room."
)


class AdminError(ValueError):
    """An admin action was refused; the message is words for the user."""


@dataclass(frozen=True)
class AdminDeps:
    """The install's identity, folders and sync engine, plus a clock for entry times."""

    identity: LoadedIdentity
    state_dir: Path
    rooms_home: Path
    engine: SyncEngine
    clock: Callable[[], float] = time.time


def admin_deps(context: Any) -> AdminDeps:
    """The deps from a daemon context (duck-typed: identity, state_dir, component("sync"))."""
    return AdminDeps(context.identity, context.state_dir, rooms_home(), context.component("sync"))


def open_room(deps: AdminDeps, room_id: str) -> OpenRoom:
    """The open room, or AdminError "No such room." (or that its folder is missing)."""
    room = deps.engine.rooms.get(room_id)
    if room is None:
        raise AdminError(deps.engine.rooms.folder_missing(room_id) or "No such room.")
    return room


def sign(
    deps: AdminDeps,
    room_id: str,
    op: str,
    fields: Mapping[str, Any],
    *,
    key: Ed25519PrivateKey | None = None,
    finish: Callable[[dict], dict] | None = None,
    precheck: bool = True,
    parent: str | None = None,
) -> dict[str, Any]:
    """Sign `op` with our identity key (or `key`) and append it. `parent` is for a rotate only.

    Returns `{"entry": hash, "also": lines}`: `also` says in words what else changed, because of
    entries others signed at the same time (almost always empty).

    Raises:
        AdminError: the schema refuses it or the room's log would drop it (in words); not stored.
    """
    draft = Draft(op, fields, int(deps.clock()), finish, parent, precheck)
    try:
        entry, changes = append_draft(
            deps.engine, room_id, key or deps.identity.identity_key, draft
        )
    except EntryRefused as error:
        raise AdminError(str(error)) from error
    if changes:
        log.warning("%s in room %s also changed: %s", op, room_id[:12], [c.fact for c in changes])
    return {"entry": entry, "also": change_lines(changes, {})}
