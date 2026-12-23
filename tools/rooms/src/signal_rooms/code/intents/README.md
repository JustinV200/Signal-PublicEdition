# code/intents

Intent announcements (spec 7.9a): what an agent says it is about to work on, which ones are still
active, and the plain path-prefix overlap check. Pure logic: no model call, no network, no daemon.
The glue (U25 tools, U13a sync, U29 events) turns accepted `intent` log items into `IntentRecord`s.

## API
- `start_fields(repo, branch, paths, task)`, `end_fields(start)`: build item fields (`IntentError` if bad).
- `parse_intent(record)` -> `Intent | IntentEnd`; refuses malformed or hostile fields whole.
- `active_intents(records, now, last_activity)`: starts not ended by their author and not idle 2 h.
- `live_starts(parsed, now, last_activity)`: the same for items the caller has already parsed.
- `overlaps(new, active)` -> one `OverlapWarning` per other member; `warning_text(warning, name_of)`.
- `index_paths(paths)` -> `IndexedPaths`, `shared_paths(first, second)`: the path matching itself, for
  callers that compare one intent many times.
- `render_member_log(records)`, `write_member_logs(room_folder, records)`: `intents/<fingerprint>.log`.

## Field shapes (top level of an `intent` item)
- start: `{"intent": "start", "repo": <16 hex>, "branch": str, "paths": [str, ...], "task": str}`
- end: `{"intent": "end", "start": <64 hex hash of the start item>}`

Limits: 1..64 unique paths of at most 400 chars (a trailing `/` marks a folder), task 200, branch 200.

## `last_activity(author, repo) -> int | None`
The caller picks it per mode. Full trust: that member's latest WIP snapshot time for the repo (own
snapshots for self, received bundles for peers). Secure: own last local commit or agent activity
for self; for peers their latest room item ts. The author's own daemon also posts an `end` when
its task ends or its own idle passes 2 h.

## Notes
- The rendered `intents/` folder is a cache like `chat.md`: U22's folder scanner must skip it.
- Depends on `code.repos`, `checks`, `identity`, `owner_only`.
