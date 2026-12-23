# rooms/chat

The chat of a room or a DM (U42 part C): the thread's log and the typing line.

Public API (`index.ts`): `ChatThread` (`{ room, unread, now }`) and `ThreadProps`.

Inside:

- `ChatThread.tsx` reads the thread and, in a room, the members (for `Seen by everyone` and your @names, `yourLabels.ts`).
- `ChatEmpty.tsx` says why a thread may be empty.
- `useTyping.ts` over `watchTyping.ts` (no React) holds who is typing. It forgets everyone on a resync, a hidden page, a dropped stream, a failed read of the thread or the room and a room without presence.
- `TypingLine.tsx` and `typingWords.ts`: the count first, then up to two people through `SaidName`.

Depends on `api/rooms`, `state`, `ui`, `empty` and, inside rooms, `thread`, `said`, `live` and `words`.
