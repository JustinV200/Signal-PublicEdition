"""signal_rooms.files.folder_mark: the id a room folder carries, to tell it from a recreated one."""

from signal_rooms.files.folder_mark.marker import MARKER_NAME, FolderMarkError, folder_mark

__all__ = ["MARKER_NAME", "FolderMarkError", "folder_mark"]
