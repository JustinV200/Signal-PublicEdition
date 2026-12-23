# Job hunt settings

The notes box and the run settings panel under the job hunt page's run line. `JobhuntSettings.tsx` reads `GET /api/tools/jobhunt/run-settings` (`useRunSettings.ts`) on mount and after each write, and shows the notes (`notes/`) and the panel (`RunSettingsForm.tsx`), or the server's words when this edition has no settings CLI, or the error words with Check again.

- `parseRunSettings.ts`: the boundary parser for the GET (the `jobhunt show --json` object plus `available`). A wrong or missing block reads as null.
- `draft.ts`: pure edits to the draft (times, days, steppers, chips), `problemOf`, and `toBody` (the blocks with the server's key names, or null when nothing changed).
- `settingsWords.ts`: the summary line, the next-run words and why none is planned, a note's time, the recommended model.
- `RunSettingsForm.tsx` (draft, Save, Resume now) with `SchedulePanel.tsx` (set times or every N hours, days as toggle buttons), `WhatToLookFor.tsx` (field, roles, level, places, job sources and the advanced board scan words; an older CLI shows only roles and places), `RunPanel.tsx` (steppers, the shared `models/ModelChoice`, pause), `ChipList.tsx`. The steppers are `ui`'s `Stepper`.
- `notes/`: `NotesPanel.tsx` (the box, an optional file uploaded first through `postToolFile`) and `NoteList.tsx` (Remove asks in place).

Times and days are only ever picked. Every state is a word and a mark. Notes, chips and file names are text nodes. Depends on `../parse`-free `jobhuntWords` (`dayTimeWords`), `../../desk.module.css`, `../../../../api`, `../../../../models`, `../../../../ui`.
