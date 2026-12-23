# signal_brief.upkeep

Keeps the open waits from piling up.

- `stale_after(paths)`: how long an open wait may go untouched, from `tools/brief/brief.toml` (`[stale] after_days`, 1-365, default 14). A missing or bad file gives the default.
- `is_stale(entry, now, after)`: an open wait last touched at least `after` ago, or marked stale by hand. Derived, never written for age. Stale waits are listed apart and don't count as "needs you".
- `answer_entry(paths, ref, value, now)` (`answer.py`): under the lock, checks the answer against the wait's ask, stores it and closes the wait as `answered`. `snooze_entries(paths, refs, until, now)` and `is_snoozed(entry, now)` (`snooze.py`): an open wait with `snoozed_until` ahead of now; it's left out of the counts and of triage, up to 30 days, undone by `revert_op`.
- `close_entries(paths, refs, reason, now)` (`resolved`, `superseded`, `duplicate`), `mark_stale`, `reopen_entry`, `revert_op(paths, op, now)`: each takes the lock once and writes one batch under one op id. `OpResult` holds the op, the lines written and the refs skipped. `revert_op` reopens every entry still carrying the op and closes the waits a merge created under it (it refuses, writing nothing, if such a wait was changed since).
- `merge_entries(paths, refs, title_from, now)`: folds 2-10 open waits into one new wait (title from `title_from`, highest priority, untrusted if any member is, keyed `brief:merge:<op>:<n>`) and closes the sources as `duplicate` under one op. `MergeGroup` is a refs-and-title ref pair; `write_merge_locked` writes one merged wait for a caller holding the lock; `plan_cleanup` is the pure family grouping.
- `run_cleanup(paths, now, apply, undo_for)`: groups open waits by family (or an inferred `legacy:<source>:<hash>` family, `legacy.py`), keeps each group's newest and closes the rest as superseded. A dry run writes nothing; applied, it logs one decision whose undo reverts the batch. Output holds refs and family keys only.

Depends on: `log`, `store`, `paths`.
