# repos.life_sync

Commits the main checkout's live `life/` notes as one `life: sync` commit, so manager landings and worktrees see current notes. Never pushes.

- `rules.py`: `skip_reason` (temp and lock files, secret-looking names, media and archives, files over 5 MB, files changed in the last minute, `life/areas/job-search/`).
- `status.py`: `pending_life_paths` (read-only `git status`).
- `lock.py`: `main_checkout_lock` (`.git/signal-main-checkout.lock`, stale after 10 minutes; raises `LockBusy`).
- `sync.py`: `sync_life(repo, message=, dry_run=)` returns a `LifeSyncResult`. Explicit paths only, so other staged files stay staged. A dry run writes nothing.
- `landing.py`: `sync_then_land` takes the lock, syncs, then `land_worktree`.

Used by `sessions life-sync`, `sessions land` and the daemon's `background/life_sync.py`.

Depends on: `repos.worktrees` (git helpers, `land_worktree`) and `repos.containment`.
