# uiprefs

The page's UI choices (plan D2, ds1 5.6), saved through `GET` / `POST /api/ui/prefs` into `.state/ui.json` and kept in the store's `uiPrefs`.

- `useUiPrefs.ts`: `useLoadUiPrefs()` reads them once after sign-in (the app's gate waits for it; a failed read falls back to both windows), and `useSaveUiPrefs()` saves a change and puts the answer in the store.
- `HeaderUsageChoice.tsx`: Advanced's Header usage, a checkbox per window (`5-hour window`, `Weekly window`) with a line saying what shows.

Public API: `index.ts`. Depends on `api`, `state` and `ui`.
