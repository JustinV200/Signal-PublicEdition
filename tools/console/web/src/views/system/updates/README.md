# views/system/updates

System's UPDATES group, the web half of the public edition's update button (`refdocs/specs/public-update-button/spec.md`, 7.4, 7.5 and 8). It shows only while `state.updates` holds a status; the private edition's 404 from `GET /api/updates` leaves it null, so no card, status-line button or Commands entry appears.

- `UpdatesSection.tsx`: the card. Status in words led by a ui `Mark` (`Up to date · checked 14:02`, `Update available · 5 new commits`, `Needs Claude · 2 files clash: a, b`, `Can't check · <why>`), the "Your edits will be saved in a commit first." note, and the buttons: `Check now`, `Update` (state available), `Hand to Claude` (state needs Claude; `setup`'s `HandToClaude` with the server's prompt: sent to the linked session, else copied with the paste note) and `Undo last update` (asks y / n first). An update or undo streams into `setup`'s `OutputLog` through `useStreamRun`. It takes the `updateIntent` a Commands entry leaves, once.
- `useUpdateActions.ts`: the card's actions (check, update, undo with its y / n, the Commands hand-off and the `updateIntent` it takes once); every finished run re-reads the status, so a clash (exit 3) shows the needs Claude state. `UpdateButtons.tsx` is the button row.
- `UndoConfirm.tsx`: the y / n question, `input`'s `ConfirmLine` in place, with its own y / n / Esc keys.
- `useUpdatePrompt.ts`: reads `GET /api/updates/prompt` while the card needs it.
- `updateWords.ts`: the status words and the edits note (pure; tested).

The status itself is read into the store by `app`'s `useUpdates` (on load, every 5 minutes, and after each check, update or undo).

Public API: `UpdatesSection`, `updateLook`, `savesEditsNote`. Depends on `api`, `state`, `ui`, `time`, `input` and `setup`.
