# named

The managers the owner set up by name in Settings > Named managers, read from `tools/console/.state/named-managers.json` in the main checkout. The console alone writes it (`signal_console/named_managers/`).

- `load_setups() -> tuple[NamedSetup, ...]`, `find_by_name(name)` (spaces around it and upper case don't matter), `find_by_id(id)`: each reads the file again. A missing file means none.
- `NamedSetup(id, name, model, repo, instructions)`: `id` stays when the owner renames it. `model` None is the usual model for managers, `repo` None is Signal's own folder.
- Any wrong value anywhere raises `SetupsUnreadable`, so an agent never starts without its owner's instructions because part of the file was damaged. The rules are those of the console's `fields.py` and `reader.py`; change both together, or its Restore can't repair what this refuses. The model's name is not checked here: opening refuses a bad one.

On a local model, a named manager never moves to a cloud model by itself. But its questions and approval requests are relayed to main, main can read its last replies, and its helpers may run on a cloud model. For text that must stay on this PC, use a private job (`daemon/private/`).

What the daemon does with them: `daemon/named/`. Depends on `models` (finding the main checkout, reading a file that's being replaced).
