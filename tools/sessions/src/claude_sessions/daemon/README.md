# daemon

The process that holds live managed sessions, one per agent (`sessions serve`).

- Agents have a role (spec 7.1-7.3): `main` (at most one), `manager`, or `adopted` (a Claude session started elsewhere and resumed here).
- `SessionManager(ManagerDeps)`: `create_manager`, `ensure_main`, `send` (queued while busy; `interrupt=True` for Stop & send), `interrupt`, `status`, `resume`, `adopt`, `stop`, `remove`, `update`, `tree`, `subscribe`, `list`, `session`, `stop_all`. It persists every record after each change. `ManagerDeps` (`deps.py`) carries the store, adapter, approver, notifier, transcript lookup, clock, repo roots, the event bus, the question router (`questions`, which the `answer_question` op reaches as `SessionManager.questions`) and the wait registry (`waits`, which the waits ops and `remove_agent` reach as `SessionManager.waits`; `tree` and `status` show each agent's open waits).
  - `load()` marks sessions that were live as `stopped`, and demotes all but the newest `main` if a file holds several (`records.demote_extra_mains`).
  - `create_manager(AgentRequest)` takes optional `cwd`, `worktree` and `branch`; the CLI runs in `cwd`, else `worktree`, else `repo`. A manager's `parent` is main's id when main exists.
  - `ensure_main(AgentRequest)` returns main, creating it only when there is none. The `ensure_main` op then restarts a main that isn't live and resets its keeper's count (`lifecycle/`).
  - `remove` stops an agent and drops its record (never main); `update` changes `name`, `current_task`, `progress_pct` or `next_step`.
  - `tree()` is `daemon.tree.build_tree`: main, then every other agent oldest first.
  - `subscribe(client)` builds the snapshot (`events.build_snapshot`) and subscribes to the bus with no await in between, so no event is missed or repeated.
  - A session that answered a room is never opened: `resume`, `adopt` and a restart from the transcript refuse it (`repos.room_answer`). Where the transcript can't tell, only main and manager records are still opened.
  - `resume` accepts a managed id or a Claude session id. An unmanaged session is adopted (role `adopted`) by looking up its transcript's `cwd`. It refuses a session Claude Code's registry shows open in another process (two writers fork a transcript); an adopted live session is taken over once it is closed there.
  - `adopt(pid, claude_session_id, prompt=None, mark=None)` adopts a session open in VS Code or a terminal as a manager under main, and the `list_live` op (`ipc/ops/agents/list_live.py`, straight from the registry) lists the ones that can be adopted (see `adopt/`). Its `ManagedSession.can_control` is false, so compact and clear are refused.
  - `session(agent_id)` returns the `ManagedSession`, for daemon services that act on it (the context keeper).
- `agent_table.py`: `AgentTable`, the base of `SessionManager`: holds the sessions, loads, saves and shows them (`status`, `tree`, `subscribe`, `list`, `session`, `stop_all`). `stop_all` sets `is_closing` first; no process starts after that.
- `helper_table.py`: `HelperTable`, `AgentTable`'s part for helpers.
- `adopt_table.py`: `AdoptTable`, `SessionManager.adopt` (taking over a session open elsewhere).
- `helpers/`: the builders and reviewers Signal starts for a manager (its README).
- `fallback/`: moves a job off a local model that isn't up to it (its README).
- `private/`: private jobs, run on a local model only (see its README). Their records are in `private-agents.json`.
- `named/`: the managers the owner set up by name (see its README). `send` starts one that isn't running.
- `records.py`: new record ids, the one-main rule on load, and which fields `update` may change. `lookup.py`: finding main, a session by id or Claude id, the live session on a transcript, and an earlier adoption to reuse (`find_readoptable`).
- `dispatch(manager, request, on_shutdown, approvals=None)`: runs a validated request through its op from the registry (`ipc/ops/<group>/<op>.py`, found by `ipc.ops.op_registry`). Adding an op is adding its file there; nothing in the daemon changes.
- `DaemonServer(manager, ListenSpec(host, port, token_file), on_shutdown, approvals=None)`: `approvals` is what the approvals ops act on (serve() always passes it). It binds loopback only and requires the token on every request.
  - `bind()` takes the port alone; `start()` binds if needed, writes a fresh token to `token_file` only once the bind succeeded, then starts accepting connections. A second daemon that loses the port never replaces the live token.
  - A malformed or unauthenticated line gets one error reply, then the connection is closed.
  - A `subscribe` request gets `{"ok": true, "result": {"client"}}`, then the connection carries the event stream (`events.feed_subscription`) until either side ends it. `close()` ends every stream first.
  - Refusals (`SessionError`, `PermissionModeError`, `WorktreeError`, `QuestionError`) become error replies; unexpected failures are logged and reported as internal errors.
- **The room mark:** an agent given text from a room is marked (`room_mark/`, `room_text/`), saved before the text is delivered and before a launch. `dispatch` withholds a marked agent's words from any unmarked caller that names itself (`sender`). `owner_start/` is the owner's way to a new unmarked manager.
- **Needs the owner:** `report_progress` with `needs_owner` sets a flag (`tasks/needs_owner.py`), and main is told once (`main_relay`).
- `SessionManager` checks every folder (start, resume, adopt) with `repos.require_inside_roots`.
- `serve(settings, approver=None, adapter=None)`: wires the real parts together, with one `EventBus`, and runs until `shutdown` or Ctrl+C. It builds the `approvals.ApprovalRouter` (`build_approval_router`: console cards, the desktop dialog, viewer presence, `.state/full-auto.json` and the brief log) and passes it as the approver and to the server; a test's `approver` replaces it only as the approver. It also builds the `daemon.waits.WaitRegistry` (`.state/waits.json`, the real `scheduler` CLI) and the `daemon.questions.QuestionRouter` (the 15-minute `Settings.question_timeout_s`, the desktop choose dialog, and the approvals' viewer presence). On the way out it waits for the last full-auto brief entries. Once the agents are loaded it starts the background services (`background.start_services`) and stops them on the way out. `adapter` is an `agents.AgentAdapter`; None means the real `ClaudeAdapter`.
  - It binds the port before migrating an old `.state/sessions.json` to `.state/agents.json` (`migrate_sessions_file`) and loading it, so a second daemon that can't bind never moves or rewrites the live one's file. Then the server publishes the token in `.state/token` (`.state/token-<port>` on a non-default port).
  - Every session is stopped on the way out, before the port is released.
- `rooms/`: rooms' runs on this PC, one agent per run (see its README).
- `kill_children_with_daemon()` (`job_object.py`): puts the daemon in a `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK` job, so a hard crash also kills its `claude.exe` processes and their MCP servers. Breakaway lets only a child started with `CREATE_BREAKAWAY_FROM_JOB` (the console) leave the job and survive a daemon restart. On POSIX it does nothing (serve() turns SIGTERM into a clean shutdown); the kill comes from `agents/claude/pdeathsig_exec.py`, which starts each `claude` with `PR_SET_PDEATHSIG` so the kernel SIGKILLs it when the daemon dies (its MCP servers see stdin close).
- `tasks/`: derives the console's Tasks page data from the tree for the `tasks` op; the `report_progress` op stores a manager's percent and next step (see its README).
- `session/`: one managed session, its record, store and views (see its README).
- `tree/`: the agent tree the `tree` op returns (see its README).
- `events/`: the event bus, per-session publishing with turn ids, snapshots and the IPC feed (see its README).
- `throttled_mode/`: fewer agents at once while it is on, and the line of those waiting (see its README).
- `questions/`: agents' questions to the owner, routed like approvals but never answered by full auto (see its README).
- `waits/`: agents' waits, each a scheduler item made and deleted through the `scheduler` CLI (spec 7.18, D14; see its README).
- `background/`: bus subscribers started with the daemon, one module each (see its README).
- `main_relay/`: the relay loop and note escaping the background relays to main share (see its README).
- `adopt/`: adopting a session open in VS Code or a terminal: the registry, the inbox, reading the transcript, and the `LiveAdapter` (see its README).
- `context/`: context management: the compact and clear rules, clearing through a handoff doc, and the keeper behind the `compact` and `clear` ops (see its README).
- `lifecycle/`: restarting an agent whose CLI is gone (from its transcript, or its handoff) for the `restart` and `ensure_main` ops, and `MainKeeper`, which keeps main up and gives up after too many restarts (see its README).

Depends on: `daemon.room_mark`, `daemon.room_text`, `daemon.owner_start`, `daemon.session`, `daemon.questions`, `daemon.waits`, `daemon.throttled_mode`, `daemon.tasks`, `daemon.events`, `daemon.context`, `daemon.lifecycle`, `daemon.adopt`, `ipc`, `approvals`, `notify`, `repos`, `agents`, `config`, `tokens`, and `signal_hub_notify` (`packages/hubnotify`) for the `Notifier`.
