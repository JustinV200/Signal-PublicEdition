# signal_brief.log

The event log (`events.jsonl`), its numbering and the bookmark.

- `append_entry(paths, new, now)`: validates (`validate.py`), then under the lock gives the line the next seq and, for a key's first line, a permanent ref (kind letter plus that letter's next count, like `D7`). Later lines for the key keep its ref. A line whose digest matches its key's current one isn't written.
- `resolve_entry(paths, key_or_ref, now)`; `append_locked(paths, new, now, state)` for callers holding the lock (it never supersedes); `append_lines_locked` writes a batch of new states for existing entries in one append.
- A line also has `reason` (`resolved`, `superseded`, `duplicate`, or `stale` for an explicit mark), `op` (the batch id) and, on the entry, an optional `family`. The optional content fields are `family`, `ask` (`ask.py`: what answer a wait takes and `check_answer`; kinds `long_text` and `date`, and an optional `"decline": true` that accepts "Decline to answer"), `logger` (the agent id that logged it) and `answer` (set only by `answer_entry`); `reason` can also be `answered`. A line may carry `snoozed_until` (an unchanged re-log of a snoozed wait keeps the snooze). Lines without these still read, with the same digest. Logging a wait with a family supersedes older open waits in it (`close.py`).
- `current_entries(paths)`: the folded log (each key's last line), oldest first. `find_entry` matches a ref, then a key.
- Compaction (`compact.py`): past 512 KB or weekly, keep each key's last line and drop closed keys (anything but an open wait) over 30 days old that the owner has been briefed on (at or before the bookmark). An entry past the bookmark stays however old. Counters outlive it, so refs never move.
- `read_through`, `advance_through_locked`: `bookmark.json`, only forward.

Depends on: `store`, `text`, `times`, `paths`.
