# settings/sections/skills

Settings > Skills (ds2 2, 3, 5), the page's second section (`order = 20`). `section.tsx` is the module the page's glob finds; its root carries `id="settings-skills"` (`SKILLS_SECTION_ID`, which the composer's `All skills…` scrolls to) and takes focus after an install.

- Root: `SkillsSection.tsx` (which of the list, panels and review shows, and the actions), `useSkillsData.ts` (reads the catalog and waiting imports; keeps the last good lists on a failed read), `skills.module.css`.
- `list/`: `SkillsList.tsx`, `SkillRow.tsx`, `PendingRow.tsx`, `MakingRow.tsx`, and `listModel.ts` (search, groups, row notes, header counts, Making rows from the agent tree: managers on a `scratch/` branch).
- The import and Make one panels, the review screen and `listWords` are in the shared `skills` package (`src/skills/`).

## Decisions

- The name clash step is in the Import panel: the server names the skill at import, so a taken name is refused before anything is quarantined and Approve takes only `{name, digest}`. Replace follows the server's `canReplace` (Yours or a waiting import; never Signal or plugin skills).
- A tool skill (setup copies it into the user's folder; the server sets `installedWith`) reads "■ Signal · installed with <tool>", in words, not colour.
- Approve always sends the digest of the review on screen. A `changed` reply swaps in the fresh review under a banner.
- A file's buttons sit in its body, not its `<summary>`, which would toggle the block on click.
- The server's words are shown as they come (`✗ <words>`); the page doesn't rewrite them.
- Making rows come from the agent tree; Stop calls `POST /api/skills/make/stop`, which removes only a scratch manager.

Depends on `api`, `empty`, `skills`, `state`, `ui` and `settingskit` (`Section`).
