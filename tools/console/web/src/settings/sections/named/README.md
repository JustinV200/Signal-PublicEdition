# settings/sections/named

Settings > Named managers (`order = 45`): the managers the owner set up and talks to directly.

- `section.tsx` (the states: reading, couldn't read, damaged, none, the list), `ManagerRow.tsx` (a row, Open, Delete), `Damaged.tsx` (restore the last good copy), `ReadProblem.tsx` (a failed read and its Check again, for the list and the form's pickers).
- `form/`: `ManagerForm.tsx` (add and edit), `FolderField.tsx` (its folder picker) and `formStore.ts`, which holds the open form outside the page, so typed text survives a refused save and a page switch; only a good Save or Cancel drops it. While a form is open, the other Edit buttons and Add are off, and a line under the list says why.
- `listStore.ts` holds the list. A save, delete or restore that worked is shown at once, then the list is read again, so a failed or slow read never offers the old text for editing; only the newest read may answer.
- `focusBack.ts` puts lost focus back: on the button that opened a form, on Add after a delete, a restore or a good Check again, on a button that was off while it worked. A refused save focuses Save, beside the reason, or a text that is too long.
- `useOpen.ts` shows the agent on Home only once the tree lists it; before that the chat box would fall back to main.
- `held.ts` (a value held outside React, for the two stores), `words.ts` (row and count words).

Depends on `api`, `agents` (`agentLook`), `models/settings` (`useCatalog`, `roleOptions`, `nameOf`), `state`, `ui` and `settingskit`.
