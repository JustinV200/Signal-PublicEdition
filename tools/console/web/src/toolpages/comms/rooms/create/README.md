# create

The New room pane. Public API (`index.tsx`): the pane (default) and `isPlainEnter`.

- `CreatePane.tsx`: the form. The recovery code is handed to `../recovery` inside the write itself, so closing the pane can't drop it. A lost reply says the room may exist.
- `draft.ts`: what was typed, kept while the page is elsewhere.
- `folderName.ts`: the folder hint, a port of the daemon's `folder_name`.

Depends on `../nav`, `../recovery`, `../shared`, `../../../../rooms`, `../../../../api/rooms` and `../../../../ui`.
