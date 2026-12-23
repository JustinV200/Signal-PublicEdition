# settings

Reads, validates and writes `tools/jobhunt/config.toml`; holds the limits, defaults and model choices.

- Public API (`__init__.py`): `Settings` (with `ScheduleSettings`, `PauseSettings`, `RunSettings`, `ApplicantSettings`, `ScanSettings`), `DEFAULTS`, `load_settings`, `load_repaired`, `parse_settings`, `apply_changes`, `save_settings`, `require_applicant`, `require_run`, `missing_values`, `not_set_up`, `LEVELS`, `SOURCES`, `ConfigError`, `model_choices`, `run_model`, and the limits others use (`LIMITS`, `DAYS`, `NOTE_CHARS`, `MAX_NOTES`). Other packages import from `jobhunt_tool.settings` only, never `settings.model`.
- `model.py` has the limits (`PER_RUN`, `MAX_TIMES`, ...). `DEFAULTS` must equal `config.example.toml` (a test guards it).
- `[applicant]` (`account_email`, `base_resume`) and `[run] locations`, `roles`, `field`, `level` and `sources` have no default. Loading accepts them unset so the console page still opens; `require_applicant()` refuses a run or helper that needs the applicant, and `require_run()` refuses a run naming everything that is missing.
- A source is a built-in id or any name or address the user types.
- `load_repaired()` (`repair.py`) keeps every good key of a damaged config and defaults only the bad ones; a save and `show` start from it.
- `run_model()` returns the run's model capped at the model ceiling (`model_ceiling.py`, a byte copy of agentguard's). `model_choices()` fills `disabled_reason` for models above it.
- Depends on: `paths`, the standard library.
