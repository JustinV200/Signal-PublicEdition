# shell/home/start

Home's `New manager`: starts a manager that doesn't carry the room mark, after an Allow click on this PC (PC page only).

Public API (`index.ts`): `NewManager({ onOpen })`.

- `startStore.ts`: one press sends one POST; after that it only asks `result` (every 1 s while the window is open). Each form content keeps its request id (also across edits and back) until that request is known to have ended (started, denied, failed). `Open` stays off until the tree lists the new manager. The draft lives here, in memory only, so it survives leaving Home but not a reload.
- `startWords.ts`: the state's sentences, the count line and why Start is off.
- `StartForm.tsx`, `StartStatus.tsx`, `NewManager.tsx`, `useOwnerStart.ts`.
- `PrivateFields.tsx`: the `Private: local models only` switch, the local model, the ticked tools and the notes. A private start is one call with no Allow window.

Depends on `api`, `api/scheduler` (repos), `state` and `ui`.
