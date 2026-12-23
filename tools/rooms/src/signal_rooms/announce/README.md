# announce

Posts and ends `intent` items for the user's own agents (spec 7.9a), and tells the caller whose
work overlaps. It is top level because `code/` can't import `events/`.

## API
- `start_intents(deps, folder, paths, task)` -> one row per room: `{"room", "intent", "overlaps"}`,
  or `{"room", "refused"}`. Only rooms whose linked repo holds `folder` (the clone or a git
  worktree of it). Every path must pass the sharing rules, so an intent never names a hidden one.
  A start that is already live isn't signed twice; at most 20 live ones of ours per room.
- `end_intents(deps, hashes)` -> `{"ended", "unknown"}`. Only our own starts can be ended.
- `Deps` (engine, content, state_dir, own_key, clock), `AnnounceError`.

Depends on `code.git`, `code.repos`, `code.share`, `code.intents`, `events`, `choices`, `sync`,
`membership.join` and `chat`. Used by the `/code/intent/*` routes.
