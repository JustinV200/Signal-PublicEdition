# models

The model strip's data, and the picks the owner makes there. Every path comes in through `ModelFiles`, so tests use tmp copies and never the real settings.

- `files.py`: `ModelFiles(settings, backup, lock, ceiling, choices, ranking)`; `ModelFiles.for_repo(state_dir)` gives the real ones.
- `model_ceiling.py`: a byte-identical copy of `tools/agentguard/src/agentguard/model_ceiling.py` (tiers, clamp, reader). Don't edit it here; agentguard's drift test checks it.
- `ceiling_writer.py`: `write_ceiling(path, highest)` writes `{"version": 1, "highest": "haiku" | "sonnet" | "opus" | "fable" | null}` atomically to `tools/console/.state/model-ceiling.json` (null or no file = no limit; refuses anything else with `SettingsWriteError`). `ceiling_state(path)` is `{ceiling, unreadable}`; a bad file reads as `sonnet` (fail closed).
- `settings_writer.py`: `write_local_setting(SettingsFiles(settings, backup), key, value)`. Only `model` and `effortLevel`, only to `signal_modelchoice` values or removed (None). Refuses (`SettingsWriteError`) a missing or malformed file, backs it up, then re-reads it and writes only if unchanged (one retry). The file is byte-identical after any refusal.
- `picks.py`: `pick_options(target, field)` (orchestrator lists start with None, "use my user settings"; the `agents` target's `ceiling` list starts with None, "no limit") and `apply_pick(files, target, field, index)`, which holds `files.lock` and writes the settings or the ceiling. `PickError` for a bad target, field or index.
- `choices_reader.py`: `settings_block(path)`, `model-settings.json` in its own shape plus `is_unreadable`. Missing is the defaults; one bad field falls back alone.
- `choices_writer.py`: `write_choice(path, field, value, lock=, clock=)`, one checked field; other keys are kept, the last source that's on can't go off, and an unreadable file is renamed with the date first. `ChoiceError` (bad field or value), `ChoiceRefused`.
- `pin_writer.py`: `write_pin(path, model, entry, sha256=, uploader=, lock=)` saves the daemon's pin of an abliterated model's file, only while the page's hash still matches; `remove_pin` also drops the version switch that named it.
- `ranking_writer.py`: `read_rows(path)`, `set_row` (adds, changes or removes; never a `claude-` row) and `confirm_row` on `refdocs/model-ranking.md`. Each takes `was`, what the page showed, and raises `RowChanged` when the table differs; only that line changes.
- `snapshot.py`: `models_state(files)`, the `/api/state` `models` block: `orchestrator.next` (the settings' pick; null if unreadable), `agents` (the ceiling) and `choices`. `is_model_id` keeps odd text off the page.

Public API: `signal_console.models`. Depends on `paths`, `signal_jsonstate` and `signal_modelchoice`; stdlib otherwise.
