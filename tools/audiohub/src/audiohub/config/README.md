# audiohub.config

Settings for every other audiohub package: frozen dataclasses with defaults in code, an optional TOML override file, and the tool's well-known paths.

## Public API (`from audiohub.config import ...`)

- `load_settings(path: Path | None = None) -> Settings`
  - With `None`, reads `DEFAULT_CONFIG_PATH` if it exists, otherwise returns defaults.
  - An explicit path must exist.
  - Raises `ConfigError` (a `ValueError`) on unreadable or invalid TOML, unknown sections or keys, wrong types, and out-of-range numbers. The message names the file and the `section.key`.
- `Settings` has one frozen section per TOML table: `audio`, `ducking`, `stt`, `vad`, `tts`, `kernel`, `wake`, `ipc`, `phone`, `music`. The section classes (`AudioSettings`, `DuckingSettings`, ...) are exported too.
  - `music.backend` must be one of `MUSIC_BACKENDS` (`auto`, `spotify`, `smtc`).
  - List settings are tuples.
  - An int is accepted where a float is expected. NaN and infinity are rejected.
  - A `[brain]` table (from before speech went to main) is ignored with a logged warning, so an old config file still loads.
  - Change a value with `dataclasses.replace`.
- Paths:
  - `TOOL_ROOT` is `tools/audiohub`
  - `REPO_ROOT` is the monorepo root
  - `MODELS_DIR` is `tools/audiohub/models` (gitignored)
  - `CACHE_DIR` is `tools/audiohub/.cache` (gitignored), for small runtime state that must survive a crash
  - `DEFAULT_CONFIG_PATH` is `tools/audiohub/audiohub.toml` (gitignored)

Every key, with its default, is documented in `tools/audiohub/audiohub.example.toml`.

## Files

- `paths.py`: path constants. They assume uv's editable install.
- `settings.py`: section dataclasses and defaults.
- `validation.py`: `ConfigError`, the `bounded()` and `one_of()` field helpers, and per-section type/range/choice checks.
- `loader.py`: reads TOML and builds `Settings`.

## Dependencies

Standard library only (`tomllib`, `dataclasses`, `typing`). Imports nothing else from audiohub.
