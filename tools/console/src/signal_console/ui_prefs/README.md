# ui_prefs

The page's UI choices (plan D2), saved in `.state/ui.json` as `{usageWindows}`.

- `usageWindows`: the usage windows the header shows, any of `fiveHour` and `sevenDay` (both by default; empty shows nothing about usage).
- An old file may still hold a `ui` key (the retired classic / new shell flag): it is ignored on load and save, and the next save rewrites the file without it.

`store.py`: `load_ui_prefs(path)` (the saved choices, or the defaults when the file is missing or invalid) and `save_ui_prefs(path, body)` (checks, then writes; `UiPrefsError` for an unknown window; a body without `usageWindows` keeps the saved value).

Served by `GET` and `POST /api/ui/prefs` (`server/routes/ui/prefs.py`, door: local).

Public API: `signal_console.ui_prefs`. Depends on `state_files`.