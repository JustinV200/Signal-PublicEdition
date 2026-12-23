# settings/side

The frame's side Settings for Rooms (default export of `index.tsx`): this PC's, for every room.

- `Relays.tsx` and `relayDraft.ts`: the relay list, the daemon's rules (`relays/config.py`).
- `Privacy.tsx`: typing and read receipts, saved on each click.
- `saved.ts`: the heading's id, and tells a room's Relays line to read again after a save.
- After a failed read there are no switches, but both can still be turned off (`index.tsx`).

Depends on `api/rooms`, `rooms`, `ui`, `shared` and `../form`.
