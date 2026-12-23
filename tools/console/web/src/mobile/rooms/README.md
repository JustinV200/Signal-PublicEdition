# mobile/rooms

The phone page's Rooms tab: reading and chatting. The agent thread is read-only, and everything else (votes, invites, joining, files, members, code, settings, Compact and Clear) says it is done at the PC. The list, the threads and the words are `src/rooms`' own.

- `RoomsTab.tsx`: the list or the open room. `PhoneRoomList.tsx`: the list without its PC-only buttons.
- `PhoneRoom.tsx`: an open room. `RoomHeadBlock.tsx`: what stands above the thread. `RoomNotice.tsx`: a room that can't be drawn, with what you had typed.
- `RoomBox.tsx`: the box under Chat. `sendRoom.ts`: each room's draft and sending. `savedDraft.ts`: the draft on disk.

## The draft

Each room's draft is kept in `localStorage` (`signal.phone.roomDraft.<room>`, the text and whether it was on its way), because Android can drop the page at any moment. It is removed once sent or emptied. A draft found "on its way" when the page loads, or one whose send got no clear answer, comes back with "This may have gone through. Check before you try again." Nothing is ever sent without a press. Storage that is blocked or full leaves the draft in memory only.

**Public API** (`index.ts`): `RoomsTab`.

**Depends on:** `rooms`, `api/rooms`, `mobile/chat` (MessageBox), `mobile/nav`, `state`, `ui`, `time`.
