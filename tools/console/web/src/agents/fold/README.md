# agents/fold

An agent's read-only subagents behind a disclosure button: a caret and the count in words (`1 subagent`, `3 subagents`), with `aria-expanded` and `aria-controls` pointing at the list, which is always rendered and `hidden` while closed. Collapsed by default; each agent's choice is saved in this browser through `state`'s `loadOpenSubagents` and `setSubagentsOpen`. Nothing renders for 0 subagents.

Public API: `SubagentFold` (via `index.ts`). Depends on `state` and `ui`. Used by `../tree/AgentRow.tsx` and `toolpages/agents/sessions/ManagerRow.tsx` (through `agents/index.ts`).
