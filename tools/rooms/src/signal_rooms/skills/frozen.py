"""The approved copy of a skill: one JSON file outside the synced folder.

Part of skills/. File: `<state_dir>/rooms/<id>/skills/<name>/<first 16 of the digest>.json`. One
file with a short name keeps it (and the atomic write's temp) under Windows' 260-character path
limit; `load` still checks the whole digest. The paths inside are only data, so nothing in a copy
can escape, link or be half written.
"""

import base64
import json
from pathlib import Path

from signal_rooms.checks import is_hex
from signal_rooms.owner_only import write_json_atomic
from signal_rooms.paths import room_state_dir
from signal_rooms.skills.model import NAME_PATTERN, SkillFile, SkillRefused, SkillSnapshot

FROZEN_VERSION = 1
_NAME_CHARS = 16  # of the digest, in the file name only
_DAMAGED = "The approved copy is missing or damaged. Approve the skill again."


class FrozenStore:
    """Saves, loads and removes approved copies."""

    def __init__(self, state_dir: Path) -> None:
        self._state_dir = state_dir

    def _folder(self, room_id: str, name: str) -> Path:
        """The skill's folder of copies; `name` is checked before it becomes part of a path."""
        if not NAME_PATTERN.fullmatch(name):
            raise SkillRefused("bad_name", "That isn't a skill name.")
        return room_state_dir(self._state_dir, room_id) / "skills" / name

    def _file(self, room_id: str, name: str, digest: str) -> Path:
        return self._folder(room_id, name) / f"{digest[:_NAME_CHARS]}.json"

    def save(self, room_id: str, name: str, snapshot: SkillSnapshot) -> None:
        """Write the copy (owner-only, atomic).

        Raises:
            OSError: it couldn't be written.
        """
        files = [
            {"path": f.path, "data": base64.b64encode(f.data).decode("ascii")}
            for f in snapshot.files
        ]
        path = self._file(room_id, name, snapshot.digest)
        write_json_atomic(path, {"v": FROZEN_VERSION, "name": name, "files": files})

    def load(self, room_id: str, name: str, digest: str) -> SkillSnapshot:
        """The copy approved as `digest`, re-hashed.

        Raises:
            SkillRefused: "damaged" when missing, unreadable, misshapen or not that hash.
        """
        if not is_hex(digest):
            raise SkillRefused("damaged", _DAMAGED)
        path = self._file(room_id, name, digest)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data["v"] != FROZEN_VERSION or data["name"] != name:
                raise ValueError("another copy")
            files = [
                SkillFile(str(f["path"]), base64.b64decode(f["data"], validate=True))
                for f in data["files"]
            ]
            snapshot = SkillSnapshot(tuple(sorted(files, key=lambda f: f.path)))
            matches = snapshot.digest == digest
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise SkillRefused("damaged", _DAMAGED) from error
        if not matches:
            raise SkillRefused("damaged", _DAMAGED)
        return snapshot

    def prune(self, room_id: str, name: str, keep: str | None) -> None:
        """Delete the skill's copies other than `keep` (None deletes all).

        Raises:
            OSError: a copy couldn't be deleted.
        """
        for path in self._folder(room_id, name).glob("*.json"):
            if keep is None or path != self._file(room_id, name, keep):
                path.unlink(missing_ok=True)
