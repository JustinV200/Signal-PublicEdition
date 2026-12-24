# named_managers

Settings > Named managers: the owner's named, lasting agents, in `.state/named-managers.json`. The console is the only writer; the sessions daemon reads it at each open and launch.

`{"version": 1, "managers": [{"id": "<8 hex>", "name", "model": str|null, "repo": str|null, "instructions"}]}`. A null `repo` is Signal's own folder; a missing file holds none; anything malformed makes the whole file unreadable.

Limits: name 1-60 printable characters, trimmed, unique ignoring case; instructions at most 8000 characters, may be empty; at most 20 managers. A model is Claude's or `local/<id>` (`models.is_model`).

- `fields.py`: the limits and checks.
- `reader.py`: `read_managers(path)`; ValueError when damaged, OSError when it can't be read.
- `writer.py`: `save_manager(path, fields, lock=)`, `delete_manager(path, id, lock=)`, `restore_last_good(path, lock=)`, `has_last_good(path)`. `ManagerError` (bad value), `ManagerRefused` (name taken, unknown id, full, damaged or in use).

Every good write also leaves `named-managers.last-good.json`. Save and delete are refused on a damaged file (new ids would orphan each manager's agent). Restore puts the last good copy back with its ids, or with none starts empty, keeping the damaged file as `named-managers.unreadable-<date>.json`.

Depends on `signal_jsonstate` and `models`.
