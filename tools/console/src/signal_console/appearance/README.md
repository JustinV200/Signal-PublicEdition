# appearance

The console's look (plan D14): the theme and the High contrast switch, saved in `.state/appearance.json` as `{theme, highContrast}`.

- `store.py`: `THEMES` (the slugs: `quiet-desk`, `flight-deck`, `signal-box`, `paper`, `night-glass`, `sticker-sheet`, `nord`, `tokyo-night`, `midnight`), `load_appearance(path)` (the saved look, or Quiet Desk and off when the file is missing or invalid), `save_appearance(path, body)` (checks, then writes; `AppearanceError` for an unknown theme or a non-boolean `highContrast`; a key left out keeps its saved value).

Served by `GET` and `POST /api/settings/appearance` (`server/routes/appearance.py`), on the desktop page and the phone door. The state (`/api/state` and its events) carries the saved look too, so an open page on the PC follows a change made in another tab, with the CLI or by another program.

The phone has its own look in `.state/appearance-phone.json`: the same routes on the phone door read and write that file, and the phone's state leaves the PC's look out. `start_phone_appearance(path)` copies the PC's look there the first time the door opens; after that neither changes the other.

Public API: `signal_console.appearance`. Depends on `state_files`.
