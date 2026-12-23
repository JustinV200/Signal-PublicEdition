# server/routes/ui

`prefs.py`: `GET` and `POST /api/ui/prefs` (door: local), the page's `{usageWindows}` from `signal_console.ui_prefs` (`.state/ui.json`): which usage windows the header shows. POST checks the body (400 for an unknown window); leaving `usageWindows` out keeps the saved value, and any other key (an old page's `ui`) is ignored.