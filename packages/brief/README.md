# signal_brief (packages/brief)

The owner's catch-up brief as a library: the event log every producer writes to, the bookmark of what the owner has seen, away mode, presence, the rules for when to offer a brief, the composer and the acks. Stdlib only, plus `signal_untrusted` for the frame and `signal_jsonstate` (`packages/jsonstate`) for the lock and atomic files. Design: `refdocs/research/brief-me.md` (phase 1).

Producers depend only on this package. `tools/brief` puts it in front of Claude sessions (MCP server, CLI, prompt hook).

## State

Everything lives in `tools/brief/.state/` (gitignored); `BriefPaths()` finds it from this package's place in the repo. Every file is read, changed and atomically replaced under one lock, `events.lock` (`msvcrt.locking`, 2 s wait). Readers need no lock.

| File | Holds |
|---|---|
| `events.jsonl` | the log, one entry per line |
| `counters.json` | last seq, each ref letter's count, delivery count, last compaction |
| `bookmark.json` | `through`: the newest seq the owner has seen (only moves forward) |
| `away.json` | `on`, `since` (when it began), `until` (its end), `until_given` (the owner gave the end, else the 3-day default), `note`, `since_seq` (the seq when it began) |
| `presence.json` | `last_human_at`, the due full brief, the morning rule's day |
| `shown.json` | the last 50 deliveries (none over 7 days) and their acks |

## Public API (`from signal_brief import ...`)

- **Log.** `append_entry(paths, NewEntry(kind, title, key, detail, undo, priority, untrusted, source), now) -> Entry`. Kinds in section order: `waiting`, `decision` (needs `undo`), `heads_up`, `new`, `done`. Raises `ValueError` for a bad entry and `BriefLogError` when the state can't be locked or written (producers log it). A `family` (a key) on a wait closes older open waits in it as `superseded`. `resolve_entry`, `current_entries`, `find_entry`, `read_through`.
- **Answers.** A wait may carry an `ask` (`{"type": "yes_no"}`, `done`, `text`, `long_text` (up to 1000 characters, line breaks allowed), `date` (YYYY-MM-DD), or `choice` with 2-6 options of at most 40 characters; any kind but `done` may add `"decline": true`, which accepts `DECLINE_ANSWER`, "Decline to answer") and a `logger` (the managed agent id that logged it; `tools/brief` fills it from `SIGNAL_AGENT_ID`). `answer_entry(paths, ref, value, now)` stores the owner's answer in `content.answer` and closes the wait with reason `answered` (a second answer fails as already closed). A tool that logged an ask (with `logger=""`) reads the answer on its next run: `entry = find_entry(current_entries(paths), key)`; answered when `entry.reason == ANSWERED_REASON`, value in `entry.content.answer`. `snooze_entries(paths, refs, until, now)` (up to 30 days; `revert_op` wakes them) puts open waits out of every count until `until` (`is_snoozed`, `Brief.snoozed`); an unchanged re-log keeps the snooze, a changed one wakes it, and triage leaves snoozed waits alone.
- **Upkeep.** `stale_after(paths)` (`brief.toml`, default 14 days), `is_stale`, `close_entries`, `mark_stale`, `snooze_entries`, `reopen_entry`, `revert_op` (each one batch under one op id; reverting a merge closes the merged wait), `merge_entries(paths, refs, title_from, now)` (folds waits into one, closing the sources as `duplicate`), `run_cleanup(paths, now, apply, undo_for)`.
- **Triage.** `rule_plan` (exact duplicates and recurring copies among the eligible waits), `protected_reasons` and `deadline_within` (never touch security, permissions, money, sends, deletes, urgent or high priority, or a deadline within 48 hours or past), `model_pool` and `parse_proposals` (the model's merges and stale marks, kept only if they name pool refs), `apply_triage(paths, plan, now, undo_for, apply)` (re-checks under the lock, writes one op plus one "Brief triage trimmed N" decision; a dry run writes nothing). The model call itself lives in `tools/brief`.
- **Away.** `away_on(paths, now, until, note)`, `away_off(paths, now) -> held | None`, `away_status(paths, now) -> AwayStatus` (`asleep` from sleepmode's `is_asleep`, `away`, or `here`; it ends an expired away mode first), `parse_until(text, now)`, `held_count`.
- **Composing.** `compose(paths, kind="general", *, now) -> Brief` (`items`, the stale waits in `stale`, and `needs_you`, the open non-stale waits: the one count every surface shows); `render_model(brief, max_chars, titles_only)` and `render_text(brief, max_chars)` return a `Render` with the entries shown and cut. Frame model renders with `signal_untrusted.framed(line, render.body, BRIEF_TAG)`. `entry_model_data(entry)`.
- **Deliveries.** `record_delivery(paths, brief, render, DeliveryOrigin(surface, session_id, due), now)`, `load_deliveries`, `ack_delivery(paths, id, through, now)`, `relayed_through(delivery, replies, bookmark)` (the Claude session ref rule).
- **Triggers.** `on_interaction(paths, now) -> Interaction` (offer `full`, `one_liner` or None, and `gap_one_liner`: whether the 6 h gap rule holds too), `one_liner_text(brief)`. Callers run it only when the owner is present.
- **Text.** `strip_forbidden(text)` removes exactly the characters the entry checks reject (control, format, separator and invisible ones), for producers cleaning outside text; `KEY_PATTERN` is the rule an entry key must match.
- **Presence.** `idle_ms()`: milliseconds since the last input anywhere (`GetLastInputInfo`, or logind `IdleHint`/`IdleSinceHint` on Linux).

## Layout

`src/signal_brief/`: `paths.py`, `times.py`, `text.py` (the character rule), and the subpackages `store/`, `log/`, `upkeep/`, `triage/`, `presence/`, `away/`, `compose/`, `deliveries/`, `triggers/`, each with its own README. Dependencies point one way: `store` < `log` < `upkeep` < `triage` < `presence` < `away` < `compose` < `deliveries` < `triggers`.

`backup_notice.py` (between `upkeep` and `compose`): `compose` first calls `note_backup`, which reads tools/backup's `status.json` and logs no target chosen a day after setup, a backup missed for 36 hours, a key never copied, or the backup's warnings.

## Not in phase 1

Weather, schedule and due items, the morning composer, `render_speech`, board data and `brief-cache.json` (the hook composes directly: with no network yet, composing is a local file read), presence marks from the console and hub, and `set_location`.

## Tests

`uv run --frozen --no-sync pytest` covers stable refs and kept unseen entries through compaction, the entry checks, away expiry and the 17:00 day end, the interaction rules (a due brief never expires), the cut rule and the session ref rule.
