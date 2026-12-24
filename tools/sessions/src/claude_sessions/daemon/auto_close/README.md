# daemon.auto_close

Closes a manager that has been inactive (the tree's `activity` roll-up) for the `[auto_close] inactive_hours` setting (`sessions.toml`, default 2, 0 = off) with nothing of it open.

- `eligibility.py`: `close_blocker(CloseFacts, threshold_s)`, pure. Blocks, in order: not a manager, private, named (the owner set it up to stay), scratch, pinned, active, inactive too briefly, needs the owner (approval, question, an open brief wait it logged, or the brief unreadable), open waits, unlanded or uncommitted work (or git unreadable). Reported progress is not checked: a manager at 40% with nothing open is closed.
- `brief_entries.py`: `read_brief_waits()` (runs `brief waits --json`) and `close_entry_argv(...)`, a low-priority `decision` whose undo is `resume_session` with the manager's Claude session id.
- `closer.py`: `AutoCloser.tick(threshold_s)` tracks when each manager first read inactive (a daemon restart only delays closes), gathers the facts (git through `repos.worktrees.worktree_work`), then `manager.remove` and cancels its waits. It never removes the worktree or branch, and skips a manager with no Claude session (nothing to resume).

Run by `daemon/background/auto_close.py` every 5 minutes.

Depends on: `approvals` (brief command helpers), `repos.worktrees`, `daemon.session`; `daemon.manager` for type checking only.