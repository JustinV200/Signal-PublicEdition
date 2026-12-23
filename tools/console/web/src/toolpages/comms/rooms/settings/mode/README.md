# settings/mode

The MODE section: `ModeSection` (`index.tsx`).

- `modeWords.ts`: what a change does (daemon `log/rules/ops/room_ops.py`: down caps everyone at once, up waits for each opt-in, the owner's own is automatic) and each member's line.
- `OptInList.tsx`: the members part, 20 lines then `Show all`.

Depends on `api/rooms`, `rooms`, `ui`, `shared`, `members`, `../form` and `../room/useSave`.
