# models

Which model each mail-digest run uses, and the model ceiling clamp on it.

- Public API (`__init__.py`): `with_run_model(lockdown, role)` (role `digest` or `checker`), `load_models`, `RunModels`.
- `mail-digest.toml` (gitignored; `mail-digest.example.toml` is the template) holds `[models] digest` and `checker`. A missing file or key keeps the defaults in `settings.py`; a bad value keeps that key's default with a warning. `default` passes no `--model`.
- `model_ceiling.py` is a byte copy of agentguard's. The ceiling lives in the main checkout's `tools/console/.state/model-ceiling.json` and is read at every run, so lowering it applies to the next run.
- Depends on: `claude` (for `Lockdown`), `settings`.