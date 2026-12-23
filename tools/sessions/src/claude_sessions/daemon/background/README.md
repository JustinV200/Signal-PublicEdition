# daemon.background

Bus subscribers the daemon runs beside the sessions (plan "Background services").

- Every module in this folder is a service and defines `start(bus, manager)`. It subscribes with `bus.subscribe(name, max_queued=...)` and may return the `asyncio.Task` it runs in.
- `start_services(bus, manager)` (called by `serve()` once the agents are loaded) finds them with `pkgutil` and starts each. `stop_services(tasks)` cancels the returned tasks at shutdown.
- A module without `start` raises `BackgroundServiceError` when the daemon starts.
- Adding a service is adding its module here; `serve.py` doesn't change. Add it to the list below too.

Services:
- `approval_relay.py` (its relay loop and escaping are `daemon.main_relay`'s, shared with `question_relay.py`): when a manager raises an `approval` event, queues a note for main (`Mgr <name> needs approval: <tool> (approval id <id>)`). The note fences the request in escaped `<relayed_approval>` tags as data, so main asks the owner in the chat. Main's own approvals aren't relayed. When main isn't running, the note is skipped with a log.
- `context.py`: context management (`daemon.context.ContextKeeper`): compacts or clears agents whose `ctx` crosses the thresholds, and notes every compaction. It installs its keeper for the `compact` and `clear` ops, and reads its thresholds with `load_settings()` (serve's settings come from the same place).
- `main_keeper.py`: keeps main up (`daemon.lifecycle.MainKeeper`). At start it starts a main the last daemon left running. When main's CLI dies it restarts main (`lifecycle.restart_agent`) with a "main restarted" note, and gives up after `Settings.main_restart_limit` restarts within `main_restart_window_s` (main is then `stopped`, with a note). It installs its keeper so `ensure_main` and `restart` can reset the count, and reads its limits with `load_settings()`.
- `question_relay.py`: when a manager raises a `question` event, queues a note for main (`Mgr <name> has a question for the owner (question id <id>)`) with each question and its options fenced in escaped `<relayed_question>` tags as data, so main can ask the owner and relay their text or voice answer with `answer_question`. Main's own questions aren't relayed (main is waiting on them). When main isn't running, the note is skipped with a log.
- `waits.py`: refreshes the agent waits (`daemon.waits.WaitRegistry.refresh`) at start and every minute, dropping waits whose scheduler item is gone or has run. A daemon built without waits starts nothing.
- `subagents.py`: feeds the bus's subagent events into `daemon.tree.subagents`' registry, so the tree shows subagents under their agent (read-only, whole steps, no token streaming).
- `room_runs.py`: every 5 s ends room runs past their time and retries unfinished kills (`daemon.rooms`). Starting it cleans up after an earlier daemon.
- `life_sync.py`: commits the main checkout's pending `life/` notes (`repos.life_sync`) as `life: sync` every 10 minutes, first 60 s after start, under the main checkout's lock (a busy lock skips the pass). Never pushes. Logs skipped files only when the set changes, and a failed pass never stops the loop. Not started when the repo has no `life/` folder.
- `auto_close.py`: every 5 minutes closes managers inactive for `[auto_close] inactive_hours` (`sessions.toml`, default 2, 0 = off; read again each pass) with nothing open (`daemon.auto_close`): the worktree and branch are kept and the brief logs a decision with a `resume_session` undo.

Depends on: `daemon.events`, `repos.life_sync`, `daemon.main_relay`, `daemon.tree`, `daemon.auto_close`, `daemon.context`, `daemon.lifecycle`, `daemon.waits` and `config`; `daemon.manager` is imported for type checking only.
