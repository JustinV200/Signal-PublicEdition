"""One PC's folders by part id, made the same way on the old and the new PC."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from signal_fleet.errors import Refused
from signal_fleet.move import Roots
from signal_fleet.paths import FleetPaths
from signal_fleet.payload.sources import Sources

KEYFORGE_MODEL = "keyforge:model"
KEYFORGE_USERS = "keyforge:users"


@dataclass(frozen=True)
class KeyforgeDirs:
    """`model_dir` and `users_dir` as `keyforge check` prints them."""

    model: str
    users: str


def roots_of(paths: FleetPaths, sources: Sources, keyforge: KeyforgeDirs | None) -> Roots:
    """This PC's folders. A part that is one file is listed with the folder that holds it.

    Raises:
        Refused: backup lists another checkout than the one fleet runs from.
    """
    signal = sources.part("signal")
    if signal is None or Path(signal.path).resolve() != paths.repo_root.resolve():
        raise Refused("`backup sources` is for another Signal checkout than this one")
    parts = {
        part.id: str(Path(part.path).parent if part.kind == "file" else Path(part.path))
        for part in sources.parts
        if part.exists
    }
    parts["signal"] = str(paths.repo_root)
    if keyforge:
        for part_id, folder in ((KEYFORGE_MODEL, keyforge.model), (KEYFORGE_USERS, keyforge.users)):
            # There or not: a new PC has no model yet, and the old one's must land here.
            parts[part_id] = os.path.abspath(folder)
    return Roots(sys.platform, str(paths.repo_root), str(paths.home), parts)
