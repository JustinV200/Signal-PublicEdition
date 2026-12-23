# mobile/tasks

The phone page's Tasks tab: the managers' tasks (each reports with `report_progress`; the console mirrors them), read from the `tasks` SSE event (`state.tasks`). Read only, apart from Reply opening Chat.

- `TasksTab.tsx`: the tab; gives `TasksView` `nav`'s `ReplyButton` for each `needs_you` row through its `taskAction` prop.
- `TasksView.tsx`: header `TASKS  4 active - 1 needs you - overall 58%` with the usage line on the right, the active rows (those that need the owner first, then the server's order: most finished first), then `Queued: N tasks, none started` and `Done today: N` with their names. Empty: the shared `empty` state, `NOTHING IN PROGRESS`.
- `DoneGroup.tsx`: `Done today: N`; shows 6 names, and with more a `Show all N done` / `Show fewer` `ui/Button` (`expanded` sets `aria-expanded`), remembered in sessionStorage.
- `TaskRow.tsx`: `[review]  Name  60%` (the state by word, never the status number), a bold `YOU:` line on `needs_you` tasks, then `next:`, then its `action` if one was given. The row's bottom rule is its progress bar (`--pct`); a `needs_you` row reads `! [needs you]` with a 2px `--warn` bar on its left.
- `taskWords.ts`: the pure wording: `statusTag`, `headerCounts`, `usageWords`, `queuedHeading`.
- `taskOrder.ts`: `needsYouFirst`, a stable split that puts `needs_you` tasks first.

Status is always a word; colour is only a second cue, so it also works for colourblind users.

**Public API** (`index.ts`): `TasksTab`, `headerCounts` (Home's summary rows), and for the tests `DoneGroup`, `needsYouFirst`, `statusTag`, `usageWords`.

**Depends on:** `api` (types), `state`, `status` (`needsYouWords`), `time`, `empty`, `ui`, `mobile/nav`.
