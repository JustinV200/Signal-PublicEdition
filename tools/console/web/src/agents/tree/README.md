# agents/tree

The agent tree the desktop Home, the classic chat and the phone share (spec 7.1-7.2, ds1 4.2).

- `AgentTree.tsx`: main, an optional `Pinned` group, then the other managers. The daemon's order is used as is, but held while the pointer or focus is in the tree. Optional props: `renderAfter(node)` (Home's wait lines), `renderActions(node)` (Home's model button, Pin and Close; main too), `renderSubActions(node, sub)` (under a running subagent), `isModelInMeta` (default true), `isOrderHeld` (holds the order, while a model panel is open), `headerAction` (beside the `Agents` title), `onOpenSubagent(agentId, sub)` and `openSubagentId` (make subagents buttons that open a read-only transcript; without them they are plain rows, as on the phone).
- `AgentRow.tsx`: one row button (name and kind, the state in words, the task, model and cost, ctx %) with the `N new` badge, the shared `SubagentFold` under it, then the page's actions and extras. A manager's `li` has `data-agent-id`; the row button has `data-row="agent"`.
- `SubagentRow.tsx`: a read-only row, or a button named `Read <description> (read-only transcript)` when it can be opened.
- `UnreadBadge.tsx`: `● 2 new` with `aria-label="2 new messages"`.
- The hold rule (`useIsHeld` and `useSteadyOrder`, from `ui`'s `steady/`). Held while the pointer is over the tree or focus is in it and something moved in the last 2 s; while held, rows already shown keep their places, removed rows go at once and new rows join at the end of their group.
- `useNoteOpened.ts`: tells the daemon a manager was opened, at most once per agent every 30 s (fire and forget).
- `tree.module.css`: the header, group title, state and badge column, and subagent button. The rows themselves are `../agents.module.css`.

Depends on `api`, `state`, `time`, `ui` and the siblings `fold` and `model` (`modelText`). Public API is `../index.ts` (`AgentTree`).
