"""The store's errors, with messages for people: bad room data, and a room folder that is gone."""

from pathlib import Path

FOLDER_MISSING = "This room's folder is missing on this PC. Put it back, then restart Signal Rooms."


class StoreError(ValueError):
    """A rooms.json or settings.json file, or a value given to save, is invalid."""


class FolderGone(OSError):
    """A folder of a room we already had files in is missing."""


def require_folder(folder: Path) -> None:
    """Refuse a write that would recreate `folder`: a partial copy would restart our numbering.

    Raises:
        FolderGone: it isn't there (deleted, moved, or its drive unplugged).
    """
    if not folder.is_dir():
        raise FolderGone(FOLDER_MISSING)
