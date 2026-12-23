"""The watermark: the archive position of the newest message the watcher has handled.

Both the daemon and `rcs pair` write it, so writes happen under .state/rcs.lock.
The watcher only ever moves it forward (a slow poll can't undo a pair reset);
a reset sets it outright, to the archive's current highest position.
"""

from signal_jsonstate import read_json_object, state_lock, write_json_atomic

from rcs_tool.archive import ArchiveReader
from rcs_tool.config import StatePaths

_KEY = "position"


def load_watermark(paths: StatePaths) -> int | None:
    """The saved position, or None when there's none (missing or malformed file).

    Raises:
        StateFileError: The file exists but can't be read.
    """
    position = read_json_object(paths.watermark).get(_KEY)
    if isinstance(position, bool) or not isinstance(position, int) or position < 0:
        return None
    return position


def advance_watermark(paths: StatePaths, position: int) -> None:
    """Save `position` unless the saved one is already further on.

    Raises:
        StateFileError: The lock or the file couldn't be taken or written.
    """
    with state_lock(paths.lock):
        current = load_watermark(paths)
        if current is None or position > current:
            write_json_atomic(paths.watermark, {_KEY: position})


def reset_watermark(paths: StatePaths, reader: ArchiveReader) -> int:
    """Set the watermark to the archive's highest position, so nothing already there alerts.

    Returns:
        The new position.

    Raises:
        ArchiveError: The archive can't be read.
        StateFileError: The lock or the file couldn't be taken or written.
    """
    with state_lock(paths.lock):
        position = reader.max_position()
        write_json_atomic(paths.watermark, {_KEY: position})
    return position
