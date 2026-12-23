# recovery

The recovery code step (after making a room, and for a new owner) and the new owner's card.

Public API (`index.tsx`): `RecoveryPane`, `NewOwnerCard`, `holdRecoveryCode`, `releaseRecoveryCode`, `useHeldCode`, `useHeldRooms`.

Rules:

- A code is never dropped without the owner's Done. With a key the daemon keeps it and the page only shows it. With no key this page holds it until Done, or until a newer code for the room arrives.
- A code is only in this window's memory and on screen: never storage, a URL, a log, an error, a live region or a tooltip.
- Reading never deletes a code (contract Amendment 55). `recovery-saved` is sent only on Done after the tick, with the key that came with the code shown. The panel closes however it goes: a code the daemon still holds brings the card back by itself (Amendment 2).

`held.ts` (the held codes and the pure choices), `readCode.ts` (one read per room), `useShownCode.ts` (which code the pane shows), `SaveCode.tsx`, `RecoveryPane.tsx`, `NewOwnerCard.tsx`.

Depends on `../nav`, `../room/types`, `../../../../rooms`, `../../../../api/rooms`, `../../../../state` and `../../../../ui`.
