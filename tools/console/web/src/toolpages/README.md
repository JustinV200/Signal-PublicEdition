# toolpages

Each tool's page in the new shell (plan D5, D10).

- `index.ts`: the page contract and discovery. `ToolPage<Data, ListState, AdvancedData>` is ds3's slot object (`tool`, `name`, `title`, `tabWords`, `View`, `Advanced?`, `empty`, `refresh`); each `./<group>/<tool>/page.tsx` default-exports one (`satisfies ToolPage<...>`) and is found with `import.meta.glob`. `hasPage(tool)` and `pageFor(tool)` (the page, data types erased as `AnyToolPage`) read it; `ToolPageProps` is what the shell passes (`{route, tool, state: {setUp, active, showTab}}`). The folder name is the tool's setup id. `ownsSettings?` lists setting ids the page edits in its own View; the frame leaves them out of the side form and More settings (the Advanced slot still sees every row). `activityFilter?` lets a page filter Recent activity (mail's account and direction); the frame shows the filter's words above the rows. `settingsLayout?` groups the page's settings in the side form (sections, sliders, selects, `Show N more`; see the frame's `side/layout/`); the drawer's More settings leaves out the rows it names. `settingExtras?` maps a setting id to a component shown under that field in both settings forms (the Audio hub's voice Preview). No later task edits this file: pages are new folders.
- `frame/`: the page shape every tool shares (see its README). `ToolPageFrame({page, route, tool, state})` is what the shell mounts for a tool tab; `useToolTabWords(tools)` gives each shown tool tab its status words from the frame's page data.
- `agents/`: the sessions, usage and analysis-chamber pages.
- `comms/`: the mail, calendar, Texts, mail digest and brief pages (see its README).
- `hardware/`: the Audio hub, Whiteboard, Sleep mode and Fleet pages (see its README).
- `desk/`: the Trading desk, KeyForge, Job hunt, Browser and Vault pages (see its README).
- `schedule/`: the Scheduler page (see its README).

The shell gives a tool a tab, named by its page's `name`, only when it is set up, Active, Show tab on and has a page.

Depends on nothing else in `src/` (`frame/` and the groups on `toolpages` itself).
