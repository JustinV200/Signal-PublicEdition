# models/pins

The file behind an abliterated model, pinned by the owner and checked before it runs.

- `locate(url, model_id)`: the files (LM Studio through `lms ls --json`, llama.cpp through `/props`) or the digest (Ollama). Any other server, or anything missing, doubled or different, is `CantCheck`.
- `build_pin(ref, choices, listed)`: the settings entry the owner approves; it hashes every file.
- `require_pinned(ref, choices)`: before a launch or a restart. Hashes only a file whose size or time differs from the pin. A normal model is never hashed, but is refused when its file looks abliterated: a telling word in its path, another file loaded under its name (LM Studio), or a pinned abliterated model's file or digest.
- `checks`: the daemon's background checks (`start`, `stop`, `entry`, `state`), and `require`, which also remembers a changed file for the page.

The router refuses an abliterated model until the adapter sets `guards_abliterated = True`.

`checks.require(ref, choices)` is awaited before anything starts or stops: by the local agent's `prepare(spec)` (`agents/acp/opencode`), a move (before the notes turn and again before the old process closes), a job started again (`daemon/fallback`) and a live `/model` switch.

Depends on `models` and `agents.local`.
