# shell/home/tree/close

Closing managers from Home's tree (desktop only). A close stops the manager and its subagents, ends its open waits and takes it off the tree; its worktree and branch always stay.

- `CloseControl.tsx`: `Close` on a manager's row. Click shows `Checking…`, then a confirm in place (`ui/ConfirmInPlace`) worded by `closeQuestion`; a failed check still asks and says what it couldn't check. Delete presses it.
- `CloseInactive.tsx`: `Close all inactive (N)` in the tree's header, for inactive managers that aren't pinned. One confirm worded by `closeAllQuestion` (names unlanded work and the pinned ones that stay), then one request with `onlyInactive`, so the server skips any that became active or pinned meanwhile; the result line says who was closed and kept.
- `closeWords.ts` (pure): the questions and the result line.
- `useCloseCheck.ts`: the idle, checking and asking steps.
- `close.module.css`: the `Checking…` words.

Depends on `api` (`getCloseCheck`, `closeAgents`), `ui` and the tree's `useFailureWords`.
