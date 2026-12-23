# toolpages/frame

The page shape every tool shares (plan D10). A page fills two slots, its `View` and an optional `Advanced`; everything else is the frame's.

## Public API (`index.tsx`)

- `ToolPageFrame({page, route, tool, state})`: what the shell mounts for a tool tab.
- `useToolTabWords(tools)`: each shown tab's status words (`Usage 42%`), by tool id.
- `ListStateBlock`: the loading and error blocks a page's own states can reuse.
- Types `ListState` (passed to a View; it carries `checkAgain`, which re-runs the check and re-reads, and `setSheetHead`, with which a View sets the sheet's h2 title and the sources it couldn't read), `SheetHead`, `AdvancedData` (passed to Advanced), `EventsData` (an `events` page's data). Pages import these as types only.

## Slots and data flow

- `head/`: the h1 and state line (`stateLine.ts`), the attention banner (`bannerFor.ts`, `AttentionBanner.tsx`) and the Advanced drawer.
- `sheet/`: the raised View sheet (`ViewSheet.tsx`; an `events` page's header words read `live`, or `Not updating: <why>` when its view read failed), `ListStateBlock.tsx` and Recent activity (an older row shows its day; `ActivityPanel` takes an optional `filter` from the page's `activityFilter`, whose words show above the rows).
- `side/`: Status (`statusRows.ts`) and Settings (`SettingsForm.tsx` and its fields; `saveWords.ts` words a save; a page's `SideSettings` block is drawn after them, in place of `No settings` when setup has none). `layout/` (a page's `settingsLayout`: `placeRows`, `SectionBlock`, `SliderControl`, `types`) groups the form into sections with `Show N more`. A row with `choices` or `choicesFrom` is a Select (`SettingChoice`, from `views/setup`), a number shows its `unit` and range, and a page's `settingExtras` (by setting id, e.g. the Audio hub's voice Preview) show under their field through `settingExtras.ts`'s context.
- `chat/`: the chat box and Main's reply panel. The box sends through `POST /api/tools/<tool>/chat`; the server tags the message `[Signal console, from the <tool> page]`. The reply panel lists Main's replies after the page's own message (`replyRows.ts`).
- `useStripHeight.ts`: publishes the chat strip's live height as `--dock-lift` on the root element while a page is open; the question dialog (docked bottom right of `main`) uses it to stand above the strip, so it never covers Send.
- `data/`: `pageStore.ts` is a module-level store of one snapshot per tool (not React context, so the header's tabs and the page in `main` share it with no provider). `mergeRead.ts` folds a read into a snapshot: a failed part keeps the last data and records why. `usePageReads.ts` reads every part on open and on the Refresh tick, then `view,activity` every 10 s while the window is visible. A `schedules` event (state `schedulesChanged`) for this tool, or any on the Scheduler page, re-reads `view`, `activity` and `settings` at once. `useToolTabWords.ts` gives the tabs their words and reads every other shown `poll` tab's view every 30 s, one tool at a time.

## Refresh rules

- A `poll` page's `View` gets the provider's JSON (`unknown`); the page parses it at its own boundary.
- An `events` page's `View` gets `{app, read}`: the shell's store state and the last `view` read.
- The status (which runs every tool's check) is read on open, after a save and on Check again, not every 10 s.

## Rules

- Everything from a tool or an agent is text; only Main's reply goes through `Markdown`.
- Every state is a word and a `ui/Mark`; CSS holds tokens only.
- The frame never runs `setup wire`, the switches or the wizard: those buttons open Settings > Tools or the wizard, except `Add to Claude Code`, which reuses the wizard's `setup wire` route.

Depends on `../` (types), `../../api`, `../../state`, `../../ui`, `../../views/setup` (health words, `HealthFix`, `useAddToClaude`, `valueText`), `../../messages` (`MessageFrame`), `../../markdown`, `../../empty`, `../../input`, `../../keys`, `../../time`.
