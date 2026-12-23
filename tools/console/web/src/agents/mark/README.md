# agents/mark

The room mark wherever an agent is shown (U49 P1): whether it has been given text from a room. The rule: an agent never looks unmarked when it might not be. Only `mark.state === "unmarked"` (the daemon's explicit `room_mark: null`, parsed in `api/agents/mark.ts`) draws nothing.

- `markWords.ts`: pure words: `markLine` (a row's line), `blockWords` (the block's sentences), `cardNote` (shown when the asker is marked, unsure or not in the tree).
- `MarkLine.tsx`: the short line of the tree's rows and the Sessions page's rows. `MarkBlock.tsx`: the block under `AgentHead` (room, since when, who passed it on). `CardMarkNote.tsx`: the line on approval and question cards.
- `roomNames.ts`: the pure store naming a mark's room from the rooms list, read only when a room is shown, at most once a minute; a failed read is `unknown`, and `gone` only when the list is whole. `useRoomName.ts`: its hook.

A direct message's mark, including one from an earlier conversation, is named for the other person.

Public API: `index.ts` (`MarkLine`, `MarkBlock`, `CardMarkNote`, `cardNote`). Depends on `api`, `rooms` (`RoomName`), `state` and `time`.
