# votes

Join request and suggested invite cards (spec 7).

- Public API (`index.tsx`): `JoinRequestCard` and `SuggestionCard` (the room's stack), `RequestCard` (the Members tab's PENDING list; key it by the request's id), `useInvite` (send an invite and say whether it arrived).
- `voteHold.ts`: after a vote no card in the room can send until the room's data shows it, so a second press can't land on the next person. If good reads don't show a sent vote for 30 s, the hold ends and the card says to check.
- Depends on `rooms`, `api/rooms`, `ui`, `time` and `room/types`.
