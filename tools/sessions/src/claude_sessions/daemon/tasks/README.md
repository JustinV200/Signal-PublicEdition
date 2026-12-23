# daemon/tasks

Derives the console's Tasks page data from the agent tree (spec 9, plan D3); nothing is stored.

- `derive_tasks(tree)`: one task per manager (adopted sessions too; never main) in the console's shape: `active`, `queued`, `done`, `needsYou`, `overallPct`, `updatedAt`. Each task has `id`, `name`, `pct`, `status`, `number`, `next`, `you`, `updatedAt`.
- Status: a waiting approval or an error is `needs_you` (`you` says what to do); reported 100% is `done`; `working` is `building`, `idle` is `review`, anything else (`stopped`) is `queued`.
- A manager that set `needs_owner` is `needs_you` too, also when stopped or at 100%. Each task carries `room_mark` and `name_is_room_text` from its node.
- `needs_owner.py`: `NeedsOwner`, a mixin of `AgentTable`: the time of a raise (never the same text twice) and the note published on every raise and clear.
- `pct` and `next` are what the manager reported with `report_progress` (`progress_pct`, `next_step` on its record); `next` falls back to `current_task`.

Depends on: `text`.
