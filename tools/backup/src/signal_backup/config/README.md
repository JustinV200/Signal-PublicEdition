# config

Reads and checks `tools/backup/backup.toml`. No file means the defaults.

- `load_settings(paths) -> Settings`
- `check_target_apart(settings, folders)`: refuses a folder target that overlaps a backed-up folder
  (`parts.find_parts` calls it)

Depends on `paths` and `errors`. It only reads; nothing here writes the file.
