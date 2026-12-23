# api/rooms

The console's Rooms routes, typed (rooms contract parts 4, 6, 7). Import from `../../api/rooms`.

- `reads.ts`: `getRooms`, `getRoom(id, parts, signal?)` (the reply has exactly the asked parts; each is a `PagePart`), `getThread`, `getRoomsSettings`, `getPeople`, `getRoomTools`, `getJoin`, `getSummary`, `getRoomSkill`, `previewAction`, `getShareFile`. They throw as `request()` does. A summary that can't be read in full throws; one with `hash: ""` is returned and can't be used. An incomplete skill review is returned, with `digest: ""`.
- `writes/`: one function per write route. Each resolves to `RoomsResult<T>`: `done` (plus `T`), `denied` (the desktop dialog) or `refused` (`code`, `words`, `fix`, `command`, and the raw `body`). A 401, no answer or a non-JSON reply throws. `request.ts` holds `postRoom` and `postRooms`; `dms.ts` the direct message writes.
- `bus.ts`: `subscribeRoomEvents` and `subscribeRoomResync` (both return the unsubscribe). `state/useConnection.ts` publishes; the store ignores `room.*`.
- `parse/`: every reply is untrusted. A row without its id is dropped, an unknown enum reads as the least-permissive value, a missing list is `[]`. Where "none" would read as good news, a missing or odd value is null instead: `fullAuto` (row and head), `toVote` (row and overall), `sharesWaiting` (row and head), the head's `requests` and the members part's `pending`. A part's `unchecked` names the fields whose read failed (missing or odd: all of them); a `standing` named there reads as `unknown`.
- `types/`: the wire types.

All names, messages, paths and daemon words are data: render them as text, never markup or links.

Depends on `api`'s `client`, `token`, `parseFields`, `skills` (the review shape) and `toolpages` (`PagePart`).
