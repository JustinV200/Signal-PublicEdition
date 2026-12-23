# skills/make

Make one with Claude (spec 7.5a, plan D11), the console's side.

1. `start.py`: `make_request(idea, rows)` refuses when `skill-creator` isn't in the catalog (the reason points at Import), else frames a run of it for main (c03's skill frame, bound to the catalog's copy) plus a `scratch: yes` line: main gives it to a scratch manager.
2. `watch.py`: `scratch_ids(daemon)` is taken before the frame is sent. `watch_make(daemon, context, known)` polls the tree for the first scratch manager not in `known`, waits for its `progress_pct` to reach 100, imports `<worktree>/.signal-skill-draft/<name>/` with `import_folder` (it lands in "Not approved", hashed and quarantined) and removes the manager, which deletes its worktree. A manager that disappears first leaves nothing pending; a refused import (or a draft that isn't one folder) keeps the manager so the draft isn't lost.

Route: `server/routes/skills/make.py` (`POST /api/skills/make {idea}` and `POST /api/skills/make/stop {agent}`, door: local). Depends on `skills/imports`, `agents` and `agents/commands`.
