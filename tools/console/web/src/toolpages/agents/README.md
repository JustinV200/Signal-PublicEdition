# toolpages/agents

The agents group's pages. Each `<tool>/page.tsx` default-exports a `ToolPage` and is found by `toolpages/index.ts`; the folder name is the tool's setup id. The server side of each is `console/server/tool_pages/agents/<tool>.py`.

- `usage/`: the plan windows (5-hour, weekly and Fable week, each with its source and age), the agents count and the guard (new agents going ahead or paused, why, today's cost, the last `claude /usage` poll). `parse.ts` reads the provider's `view` and `advanced` JSON; `usageWords.ts` and `guardWords.ts` word them. `refresh: "poll"`.
- `shared/Meter.tsx`: a `role="meter"` bar; the number is always beside it in text.
- `agents.module.css`: shared styles for the group's pages.

- `sessions/`: every manager as a task in one list. `refresh: "events"`: it reads the shell's SSE agent tree and merges the provider's details (worktree, next step) by id. `deriveTask.ts` works a task's status out of a live node with `derive_tasks`' rules; `ManagerRow.tsx` (its subagents use `agents`' `SubagentFold`), `DoneGroup.tsx` (six rows, then `Show all N done`), `SessionsAdvanced.tsx`.
- `analysis-chamber/`: every analysis run. `refresh: "poll"`. `runWords.ts` words the status, the five-phase strip, the counts and Details' Publish and Created lines; `RunRow.tsx` with `CancelConfirm.tsx` (asks in place through `ui`'s shared confirm: Yes `y`, No `n` or Esc, focus back to the row) and `RunDetails.tsx` (`status <id>` read on open); `ChamberAdvanced.tsx`; `hide/` (Hide per row, Hide all failed, Show hidden (N) with `hidden` and Unhide; kept in this browser's localStorage; display only, never deletes runs or files).

TODO: usage draws no limit tick and no `Over the agents' limit` line, because no sessions daemon op reports `usage_five_hour_pct` and `usage_weekly_pct`. Add both when it does (the line then reads `agents pause at N%`).

Depends on `../frame` (types), `../../agents`, `../../api`, `../../context`, `../../time`, `../../ui`.
