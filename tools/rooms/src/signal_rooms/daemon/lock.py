"""The daemon's lock: byte 0 of `<state_dir>/daemon.lock`, held for the daemon's whole life.

The code is in signal_rooms/file_lock.py, which store/restore_hold.py uses too. tools/backup takes
this same lock while it puts rooms files back.
"""

from signal_rooms.file_lock import LockTimeoutError, file_lock

__all__ = ["LockTimeoutError", "file_lock"]
