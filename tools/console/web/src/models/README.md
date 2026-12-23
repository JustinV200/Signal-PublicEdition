# models

Settings > Models. Its own parts are in `settings/` (see its README). Here are the two older groups and the shared pickers.

`ModelStrip` is the Main group: what main runs now (`Now: Opus. ...`, the daemon's label for the tree node's model) and the next-session model and effort pickers, which write `.claude/settings.local.json`. `CeilingRow` is "Highest model agents may use": one picker over `models.choices.agents.ceiling` (`no limit`, haiku, sonnet, opus, fable), and a cross line while the ceiling file is unreadable (agents are then capped at sonnet).

Each picker (`PickSelect`) is the shared `Select` over the server's fixed list (`models.choices` in `/api/state`); a pick sends its index through `usePick` (POST `/api/models`), never text, and returns focus to the composer (`input`'s `focusInput`). Null options read `use my user settings`. A current value that isn't in the list shows as a disabled placeholder (`other: X`), and an unreadable settings file shows `can't read settings`. The main model picker hides options above the ceiling and marks `opus (recommended)`. `modelWords.ts` holds the wording, with one line per Claude model (the model list's facts).

`ModelChoice` is the dropdown for every per-tool model setting (a setup row with `is_model`; `SettingChoice` picks it, so Settings > Tools and every tool page get it): the model aliases, `Use the default` for `default`, `(recommended)` after the row's `recommended`, options above the ceiling hidden with a `Models above X are hidden` line. The pure helpers are `modelTier.ts` (tiers, the same rules as the Python readers' `model_ceiling.py`) and `modelOptions.ts` (labels and what the ceiling hides; `MODEL_CHOICES`, which the scheduler form's per-schedule model also uses).

Public API: `index.ts` (`ModelStrip`, `CeilingRow`, `ModelChoice`, `MODEL_CHOICES`, `modelSelectOptions`, `ceilingHiddenWords`, `aboveCeilingWords`, `isAboveCeiling`). Depends on `api`, `state`, `ui`, `input` and `settings/`.
