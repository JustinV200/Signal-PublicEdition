# rooms/composer

The box under a room's Chat and Agent tabs: Home's composer (`shell/home/composer`) with a room's own target and lists.

Public API: `index.tsx` exports `RoomComposer` (default), mounted by `room/body/RoomBody` with `key={draftKey}`. `question/` is the room agent's question, separate.

Depends on `api`, `api/rooms`, `rooms`, `shell/home/composer` and `room/` (types, `roomTitle`).

## Must never happen

- Typed text is lost: only a sent message empties the box.
- A message goes to another room or thread than the one on screen at the press.
- Anything is sent twice by itself: one POST per press, and Retry only after a definite refusal.
- A lost reply shows as sent or failed: it is kept, with "may have gone through".
- A command or skill nobody chose runs, or a `/name` goes as plain text.

## What works

Chat text, asks, room skills, your skills, `/compact` and `/clear`. `/model` goes to Settings. `/stop`, `/context` and `/cost` aren't available yet. In a Chat only room, commands and room skills are off; your own skills work. A DM lists only your own skills, and a typed room command is refused with the text kept.

One line above the box says what Send would do and stays while typing: who gets a message, and for a `/name` draft, where it runs or that it won't send (`send/sendLine.ts`). While a room is open the page's Ask Main strip says `Main` and takes no stray keys (`hasOwnBox`, set in `RoomsView`).

## Files

- `parts.ts`: the contract `commands/` and `skills/` fill (`RoomSource`).
- `source.ts`: the two as one `CommandSource`.
- `send/`: `roomSend.ts` (where a message goes), `resolve.ts` (what a `/name` means), `sendLine.ts` (the line above the box), `offReason.ts`. One write's result with a time limit is `settle` in `src/rooms/act/`, which the phone uses too.
- `commands/`, `skills/`: the two sources.

A draft lives in memory, so a page reload loses it, as on Home.
