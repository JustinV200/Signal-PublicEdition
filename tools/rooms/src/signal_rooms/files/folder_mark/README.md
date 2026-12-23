# files/folder_mark

A room folder's `.signal-folder` file: a random id, plus the file's own inode and ctime. The sync record keeps this mark next to the folder's device and file index, so a folder recreated or restored on the same inode still starts fresh.

## Public API (`from signal_rooms.files.folder_mark import ...`)

- `folder_mark(room_folder) -> str`: the mark, the marker written first if missing or unreadable.
- `FolderMarkError`: a link or folder holds the name, or it can't be written or read.
- `MARKER_NAME`.

Depends on `files.room_paths`.
