# settings/room

The ROOM section: `RoomSection` (`index.tsx`).

- `RoomName.tsx`: the name, a draft with its own Save.
- `LeaveRoom.tsx`: keep or delete your copy. Keeping asks in place; deleting asks on the desktop. The owner has no Leave here.
- `index.tsx` also has `End room` (owner, desktop dialog) and holds both results, which must outlive the controls.
- `useSave.ts`: one signing write with its result line, "also changed" notes and reread. `mode` and `agent` use it too.

Depends on `api/rooms`, `rooms`, `ui`, `nav`, `shared`, `members` (`AlsoNotes`, `useAskedFocus`) and `../form`.
