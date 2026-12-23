# rooms/files

The room's Files tab: waiting shares (`../shares`), held deletes, the head and the file list.

Public API: the default export of `index.tsx`, a `RoomTab`.

- `HeldDeletes`: `Ask for them back` only asks other members, so its words never say the files
  are back. `Delete for everyone…` opens the desktop dialog (the console's gate).
- `Open` and `Show in folder` are only on a synced row, and a script gets no `Open`. The daemon
  checks the file again at the press.
- Paths, names, labels and notes are other people's text: `visiblePath` or `SaidName`, in `bdi`.

Depends on `rooms`, `api/rooms`, `ui`, `time`, `settings/form` (`READY`) and `shares`.
