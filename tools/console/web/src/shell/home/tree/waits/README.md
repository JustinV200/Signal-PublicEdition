# shell/home/tree/waits

Each agent's waits under its row in Home's tree: `◐ Waiting for: PR #42 merges · next check 14:05` (a wait the daemon polls) or `· since 13:40` (one on an event), with `Cancel`, which asks in place (`ui/ConfirmInPlace`) and then ends the wait.

- `useWaits.ts`: reads `GET /api/scheduler/waits` on mount and every 15 s while the page is visible, grouped by agent. The sessions daemon publishes nothing when a wait comes or goes, so this poll is how the tree learns (a Cancel on the Scheduler page shows here on the next poll or mount). A failed read keeps the last list.
- `waitWords.ts`: `waitLine`, the pure words. It repeats a few lines of the Scheduler page's `whenWords` on purpose: the shell never imports a tool page's internals.
- `WaitList.tsx`: the list under one agent; it stops clicks so the tree's focus-the-composer handler doesn't fire.

Imported only by `../HomeTree.tsx`, through `AgentTree`'s `renderAfter`. Depends on `api/scheduler`, `ui` and `time`.
