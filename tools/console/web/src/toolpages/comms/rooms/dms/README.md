# dms

Direct messages (contract Amendments 53 and 63).

- `index.tsx`: the New direct message pane, a picker built from the members of the rooms on your list; someone you blocked gets an `Unblock` button.
- `RequestActions.tsx`: Accept and Block on a message request. `DmStanding.tsx`: why nobody can write. `dmWords.ts`: the state and question words.
- The DM's settings are in `../settings/dm/`.
- Public API (`index.tsx`): `NewDmPane` (default export).
- Depends on `rooms`, `api`, `api/rooms`, `state`, `ui`, `empty` and `nav`.
