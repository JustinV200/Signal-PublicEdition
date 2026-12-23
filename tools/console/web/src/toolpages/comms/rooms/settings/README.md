# rooms/settings

A room's Settings tab (`index.tsx`, the tab), and the frame's side Settings (`side/`).

- `SettingsPanel.tsx` draws the sections; `sections.ts` says which, by standing, kind, mode and what may still be on. `parts.ts` has `SectionProps`, what each section is given.
- One folder per section: `mode`, `agent`, `access` (tools and running asks), `skills`, `share`, `relay`, `room`, `ownership`, `dm` (folder, end, block, earlier conversations; the only section of a direct message). A folder that only says `Not available yet` isn't built yet.
- `form/`: the rules the sections share.

Depends on `rooms`, `api/rooms`, `ui`, `room/types`, `shared` and `join/summary`.
