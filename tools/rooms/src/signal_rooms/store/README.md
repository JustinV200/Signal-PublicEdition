# store

Small files the daemon keeps per install and per room. Only the daemon writes them.

- `rooms_index.py`: `<state>/rooms.json`, one `RoomEntry` per room (id, name, folder, status,
  added_at). `load_rooms`, `get_room`, `add_room`, `update_room`, `remove_room`.
- `room_settings.py`: `<state>/rooms/<id>/settings.json`, `RoomSettings` (member relay, tool
  picks, room full auto, skill approvals, sync email, file sharing, `contribute`: whether this
  machine runs other members' asks, None until chosen; and the two stamps, `access_rev` and
  `reset` that say what those permissions were agreed to, see `choices/`).
  `load_room_settings`, `save_room_settings`, and `update_room_settings` (load, change, save
  under one lock). Only `store`, `choices` and `membership/join/joiner/confirm.py` call
  `load_room_settings`; everything else reads through `choices`.
- `settings_checks.py`: the shape rules for tool picks and approved skills.
- `reset_notice.py`: `ResetNotice` and `DROPPABLE`, the settings a reset can switch off.
- `room_folders.py`: `folder_name(room_name)` makes a safe Windows/Linux folder name;
  `unique_folder(home, room_name, taken)` adds " (2)" on a clash. Creates nothing.
- `restore_hold.py`: `<state>/restore-hold.json`, `RestoreHold` (whose `words` say why a room is
  held and the way out). tools/backup writes `{"v": 1}` before it puts rooms files back; while the
  file is there, a room with other members signs nothing numbered until it has caught up with all
  of them, or the user runs `rooms post-anyway`. `add_room` releases a new room. The one file
  `rooms post-anyway` also writes. A file that can't be read holds every room; the error names it
  and says to replace its contents with `{"v": 1}`.
- `errors.py`: `StoreError`, raised loudly for any bad stored or submitted data (never dropped).
  `require_folder(path)` raises `FolderGone` (words: `FOLDER_MISSING`) so a write never recreates a
  room folder that vanished while the room was open.

Depends on `paths`, `owner_only` and `file_lock`.
