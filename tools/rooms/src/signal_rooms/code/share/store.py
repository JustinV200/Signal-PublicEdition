"""The frozen copies of one room: `<state>/rooms/<id>/shares/<share id>/{data, meta.json}`.

Part of code/share. `meta.json` is written last, so a folder without a readable one is a crash's
leftover. The caller serialises use (one lock per room).
"""

import json
import logging
import secrets
import shutil
from dataclasses import asdict
from pathlib import Path

from signal_rooms.checks import (
    CheckError,
    check_object,
    hex_field,
    int_field,
    is_hex,
    one_of,
    text_field,
)
from signal_rooms.code.share.freeze import DATA_NAME
from signal_rooms.code.share.model import KEEP_S, MAX_SHARE_BYTES, Share, ShareError
from signal_rooms.files import FilePathError, check_rel_path
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

log = logging.getLogger(__name__)

META_NAME = "meta.json"
ID_CHARS = 32
NO_SUCH_SHARE = "No such waiting share."
_VERSION = 1
_MAX_NAME_CHARS = 400
_META = {
    "v": one_of(_VERSION),
    "id": hex_field(ID_CHARS),
    "name": text_field(_MAX_NAME_CHARS),
    "source": text_field(_MAX_NAME_CHARS),
    "repo": hex_field(16),
    "branch": lambda value: None if isinstance(value, str) else "must be text",
    "agent": text_field(80),
    "size": int_field(0, MAX_SHARE_BYTES),
    "sha256": hex_field(),
    "asked_at": int_field(0),
}


def _meta(share: Share) -> dict:
    return {"v": _VERSION, **asdict(share)}


def check_storable(share: Share) -> None:
    """Refuse a share whose meta couldn't be read back, such as a name ending in a no-break space.

    Raises:
        ShareError: it couldn't.
    """
    try:
        check_object(_meta(share), _META, what=META_NAME)
    except CheckError as error:
        raise ShareError("A file with that name can't be shared. Rename it.") from error


class PendingStore:
    """The shares of one room."""

    def __init__(self, state_dir: Path, room_id: str) -> None:
        self._folder = room_state_dir(state_dir, room_id) / "shares"

    def new_folder(self) -> tuple[str, Path]:
        """A fresh random share id and its empty folder."""
        share_id = secrets.token_hex(ID_CHARS // 2)
        folder = self._folder / share_id
        folder.mkdir(parents=True)
        return share_id, folder

    def data(self, share_id: str) -> Path:
        """The frozen copy of a share."""
        return self._folder / share_id / DATA_NAME

    def save(self, share: Share) -> None:
        """Write the share's meta (after its data).

        Raises:
            OSError: it couldn't be written.
        """
        write_json_atomic(self._folder / share.id / META_NAME, _meta(share))

    def get(self, share_id: str) -> Share:
        """The waiting share.

        Raises:
            ShareError: there is none, or its meta is bad.
            OSError: the meta can't be read right now; the share may be fine.
        """
        if not is_hex(share_id, ID_CHARS):
            raise ShareError(NO_SUCH_SHARE)
        try:
            data = json.loads(read_text(self._folder / share_id / META_NAME))
            meta = check_object(data, _META, what=META_NAME)
            check_rel_path(f"repo/{meta['source']}")
            check_rel_path(f"repo/{meta['name']}")
        except (FileNotFoundError, ValueError, CheckError, FilePathError) as error:
            raise ShareError(NO_SUCH_SHARE) from error
        if meta["id"] != share_id or "/" in meta["name"]:
            raise ShareError(NO_SUCH_SHARE)
        return Share(**{key: value for key, value in meta.items() if key != "v"})

    # Above `list`, which shadows the builtin for annotations below it.
    def _folders(self) -> list[Path]:
        try:
            return [path for path in self._folder.iterdir() if path.is_dir()]
        except FileNotFoundError:
            return []

    def list(self) -> list[Share]:
        """Every readable share, oldest first."""
        found = []
        for folder in self._folders():
            try:
                found.append(self.get(folder.name))
            except ShareError:
                continue  # the next sweep removes it
            except OSError as error:
                log.warning("share: can't read %s yet: %s", folder.name, error)
        return sorted(found, key=lambda share: (share.asked_at, share.id))

    def read(self, share_id: str, offset: int, length: int) -> tuple[Share, bytes]:
        """The share and up to `length` bytes of its copy from `offset`.

        Raises:
            ShareError: no such share.
            OSError: the copy can't be read.
        """
        share = self.get(share_id)
        with open(self.data(share_id), "rb") as handle:
            handle.seek(offset)
            return share, handle.read(length)

    def drop(self, share_id: str) -> None:
        """Delete a share's folder; a failure is logged and the sweep tries again."""

        def note(_function, path, error) -> None:
            log.warning("share: can't remove %s: %s", path, error)

        shutil.rmtree(self._folder / share_id, onexc=note)

    def sweep(self, now: float) -> None:
        """Drop folders with a missing or bad meta and those older than KEEP_S."""
        for folder in self._folders():
            try:
                old = abs(now - self.get(folder.name).asked_at) > KEEP_S
            except ShareError:
                old = True
            except OSError:
                continue  # a passing read error (antivirus): never a reason to delete
            if old:
                self.drop(folder.name)
