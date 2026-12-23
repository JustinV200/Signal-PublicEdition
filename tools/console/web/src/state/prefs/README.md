# state/prefs

The owner's preferences that outlast a page load, kept in localStorage, inside the `state` package. Every read and write is in try/catch, so blocked storage only means the default.

- `toolSwitchRows.ts`: the tab row's last tool switch rows (`loadToolSwitchRows`, `saveToolSwitchRows`), so a cold open draws the tool tabs before the first read answers. Depends on `api`'s `parseToolSwitchRows`.
- `openSubagents.ts`: which agents' subagent lists the owner opened (`loadOpenSubagents`, `setSubagentsOpen`), under `signal-console-open-subagents`. Lists are collapsed by default, so only open ids are stored; each write re-reads storage so two toggles never overwrite each other, and the newest 100 ids are kept, which ages out ids of finished managers.

Entry point: `index.ts` (re-exported by `state/index.ts`). Depends on `state`'s `types`.
