# sessions

Lets Claude, from this repo (the VS Code chat or the audiohub voice assistant), start and drive Claude Code sessions in the owner's other local repos. It has three parts:

- **A daemon** (`sessions serve`) holds one live, headless Claude Code session per managed session.
- **An MCP server** (`sessions mcp`, server name `sessions`) exposes the daemon and the repo/transcript listings as tools.
- **A CLI** offers the same operations for a person.

Each package under `src/claude_sessions/` has its own README.

## Live sessions vs. managed sessions

| You want to... | Use |
|---|---|
| Talk to a session that is already open live: VS Code, a terminal, Remote Control or the cloud | Claude Code's built-in `ListAgents` and `SendMessage` tools. Nothing to install. |
| Start a new headless session in another local repo | `start_session` |
| Continue a past session (from `~/.claude/projects`) headlessly | `list_sessions`, then `resume_session` |
| Check on or follow up with a session this tool started | `session_status`, `send_to_session`, `stop_session`, `list_managed_sessions` |

Don't resume a session that is still open live somewhere else. Two writers on one transcript conflict.

## How a managed session behaves

- It runs in the repo folder with the owner's normal setup:
  - user, project and local settings
  - CLAUDE.md
  - the repo's MCP servers
  - the `claude_code` system prompt
- Any tool call the CLI would prompt for needs the owner's answer (spec 7.4). Subagent calls are asked about the same way.
  - Each one is published on the event stream as an `approval` event, and the `approve {id, allow}` op answers it. When it ends, an `approval_resolved` event follows.
  - **Console cards:** while the console reports an open desktop or phone page (the `viewers` op, a heartbeat every 30 s that lapses after 90 s), the call waits for the console card's answer. Being subscribed to the stream doesn't count.
  - **Desktop dialog:** otherwise a topmost Allow/Deny dialog (`signal_confirm`) opens on the PC, showing the repo and the command, path or URL. An `approve` from the chat answers it too and closes it.
  - Deny is the default button, and Allow has no keyboard shortcut.
  - The call is denied after 120 s, counting time spent queued behind other dialogs.
  - Dialogs appear one at a time, and the voice note for each comes when its dialog shows.
- **Questions** (Claude's `AskUserQuestion`, from main or a manager; spec 7.5a, plan D8) are routed the same two ways: a `question` event `{id, route, asker, repo, questions}` waits for `answer_question {id, answers | skipped}` from the console, or, with no page open, a desktop choose dialog (options, the recommended one labelled, and Other) shows it too. Each manager's question also queues a note to main, which can answer it from the owner's text or voice reply with its `answer_question` tool. A skip, a closed dialog and no answer within 15 minutes (`question_timeout_s`) tell the agent it was skipped. Full auto never answers a question. A `question_resolved` event `{id, outcome}` follows each.
- **Waits** (spec 7.18): main and managers wait on something with `wait_for` instead of polling in a turn. Each wait is a `tools/scheduler` item owned by `agent:<id>` that messages the agent once when it fires; the daemon makes and deletes it through the `scheduler` CLI with the scheduler's token, keeps `.state/waits.json`, shows open waits in the tree, and ends them when the agent is removed. A wait is refused in words while the scheduler is off or not set up. Main also gets the scheduler's own `schedule_*` tools; every other role is denied them. See `src/claude_sessions/daemon/waits/README.md`.
- **Home tree ops** (`ipc/ops/tree/`): `remove_check {id}` (what closing a manager cancels and leaves: running subagents, open waits, uncommitted and unlanded work; read only), `pin_agent {id, pinned}`, `note_interaction {id}` (the owner opened its view) and `subagent_transcript {id, sub, after?, before?}` (a page of a subagent's full log, read only).
  Also `mark_read {id?}` (zero the unread count of one agent or all); nodes carry `unread` and `last_message_at`. `remove_agent` takes `keep_worktree` (true: never touches the worktree or branch). Tree nodes carry `activity`, `idle_since`, `pinned`, `pinned_at` and `last_interaction_at`; see `src/claude_sessions/daemon/tree/README.md`.
- **Local full auto** (`set_full_auto {on}`, kept in `.state/full-auto.json`, off by default): while on, every such call is allowed at once and logged to the brief as an untrusted entry (`brief log`), except listed read-only commands, which run anyway. It is read on every call, so turning it off makes running sessions ask again. Sessions keep their permission mode, and `bypassPermissions` and the secret deny rules stay in force.
- **Read-only commands** run without asking, for every agent except a room's, private jobs included, with full auto on or off (`src/claude_sessions/read_only/README.md`). Claude Code and Codex decide that themselves for common ones; for local agents Signal knows `ls`, `cat`, `head`, `tail`, `wc`, `grep` and `rg` on the folder's own files. The owner lists others with `sessions read-only add "/usr/bin/uptime -p"`. Everything else asks.
- **Throttled mode** (`sessions throttled-mode on`, `off`, `--agents 2`, or the switch on the console's Home; off by default) is for when the owner needs the PC for something else: only that many managers work at once, and the others wait their turn and start by themselves when one finishes. Nothing that runs is stopped, and main always answers. Kept in `.state/throttled-mode.json`; see `src/claude_sessions/daemon/throttled_mode/README.md`.
- `permission_mode` can be `default`, `acceptEdits` or `plan`.
  - `acceptEdits` runs file edits without a dialog, and also the Bash commands `mkdir`, `touch`, `rm`, `rmdir`, `mv`, `cp` and `sed`, and the PowerShell cmdlets `Set-Content`, `Add-Content`, `Clear-Content` and `Remove-Item` (and their aliases) on paths inside the repo. That means it can delete or overwrite files unapproved; everything else still asks.
  - `bypassPermissions` is always refused.
  - The CLI is also told to disable it, so no settings file can turn it on.
- The CLI also gets deny rules that block reads and writes that name one of the owner's secret files, in any repo, with no dialog to click through. See `src/claude_sessions/agents/claude/README.md`.
  - They cover `.env` files, the `.state` and `.cache` folders (mail sign-ins, `google_client.json`, the whiteboard, console, sessions and hub tokens), the browser profile and screenshots, the vault store, `~/.ssh` and Claude Code's credentials.
  - `.env.example` and other `.env.*` files are blocked too.
  - The whole of every `.state` and `.cache` folder is blocked, tool logs included. To debug a tool's log, use a normal session, or approve a script that reads it in the dialog.
  - They come through flag settings, which outrank every settings file except managed settings. Deny rules merge from all sources anyway, so no repo's settings can lift them.
  - They don't stop commands that read files without naming them, such as `grep -r TOKEN .`, and 8.3 short names (`ENV~1`) may slip past.
- The audiohub voice hub (127.0.0.1:8765) hears about three events. Each message carries the hub's token from `tools/audiohub/.cache/ipc-token`. If the hub isn't running (or that file is missing), the message is logged and dropped. Delivery is shared with the browser tool through `signal_hub_notify` (`packages/hubnotify`).
  - A turn finishes: normal priority, "webshop session finished: ..."
  - A session errors: high priority.
  - A tool call needs approval: high priority.
- Sessions only run in local folders inside the repo roots, after links and junctions are followed. This applies to start, resume and adopting a past session's folder. Network (UNC) and `\\?\` paths are refused, because a folder's `.claude` settings and hooks run without a dialog.
- The daemon only answers requests that carry the token in `.state/token`, which is readable by the owner only. It hangs up on any malformed or unauthenticated line. The CLI and MCP server read the token themselves.
- Session metadata is kept in `.state/sessions.json`, so after a daemon restart `resume_session` continues a session by its managed id or its Claude session id.
- "Repos" are the git repos under the repo roots (default: the folder Signal is in; depth 4. Set `SESSIONS_REPO_ROOTS` when that is a whole drive or the home folder), plus folders under them where Claude Code has already run. Many project folders, such as `<root>/Projects/webshop`, aren't git repos themselves.

## Setup

From the repo root, `setup sync sessions` (with the daemon stopped; see `setup sync`); then from `tools/sessions`:

```
uv run sessions --help
```

Register the MCP server in the repo root's `.mcp.json`. The key must be `sessions`, because it sets the `mcp__sessions__` tool prefix.

```json
{
  "mcpServers": {
    "sessions": {
      "command": "uv",
      "args": ["run", "--project", "tools/sessions", "--frozen", "sessions", "mcp"]
    }
  }
}
```

The daemon starts by itself in the background the first time a tool or CLI command needs it.
- Its log is `.state/daemon.log`.
- It runs in a kill-on-close job object, so if it dies, its `claude.exe` processes and their MCP servers die too. The job allows breakaway, so only a child started with `CREATE_BREAKAWAY_FROM_JOB` (the console) survives a daemon restart.
- It survives the MCP server and VS Code closing.
- `sessions shutdown` stops it and its sessions.

It runs hidden (`CREATE_NO_WINDOW`), so the `claude.exe` processes it starts don't open console windows.

Model settings: `tools/sessions/models.toml`, see `claude_sessions/models`.

Optional environment overrides:

| Variable | Sets | Default |
|---|---|---|
| `SESSIONS_REPO_ROOTS` | Repo roots, `;`-separated on Windows, `:`-separated on POSIX | The folder Signal is in. Set this when that is a whole drive or the home folder |
| `SESSIONS_MAX_DEPTH` | Search depth below each root | 4 |
| `SESSIONS_DAEMON_PORT` | Daemon port | 8766 |
| `SESSIONS_HUB_PORT` | Voice hub port | 8765 |
| `SESSIONS_STATE_DIR` | State folder | `.state/` |

## CLI

```
sessions repos [QUERY] [--json]          git repos and Claude project folders (--json: [{name, path}])
sessions start REPO PROMPT [--model sonnet] [--mode default|acceptEdits|plan]
sessions send ID PROMPT                follow up (queued while it's busy)
sessions status ID [--last N]          state, cost, pending approval, newest replies
sessions resume SESSION PROMPT         continue a stopped or past session
sessions stop ID
sessions list                          managed sessions, newest first
sessions serve [--port N]              run the daemon in the foreground
sessions mcp                           the stdio MCP server
sessions read-only [add|remove COMMAND ...]  the commands agents run without asking
sessions shutdown                      stop all sessions and the daemon
sessions check                         health check for setup: repos found, daemon running (never starts it)
sessions land AGENT_ID                 rebase a manager's branch and fast-forward the default branch
sessions life-sync [--repo P] [--message "life: ..."] [--dry-run]   commit the main checkout's pending life/ notes
sessions room-run start|result|stop|tools          one JSON object on stdin; prints one JSON line
sessions room-request start|result                 same shape: run another member's room request
```

**Room runs** (spec 7.7a, 7.8). Rooms asks this PC for work as runs: one agent, one prompt and one answer under an id rooms chose, which starts at most once, ever (`daemon/rooms/`). The room's mode fixes the tools (`roles/room_limits.py`: read-only agent reads only, secure and full trust get the room's picks, chat only has none), file tools are confined to the run's folder (a picked shell can't be), and a sticky `room_origin` tag goes in `agents.json`. Everything a run started is killed with it, and it is gone at its time limit. MCP servers a run picks run outside the owner's sandbox, as in the owner's own sessions. `sessions room-run` (the `room_run_*` ops) is how the rooms tool drives it: `start` returns at once and `result` is polled; `sessions room-request` is the older shape for another member's request. With `SIGNAL_SESSIONS_STUB_AGENT=1` the daemon answers with a deterministic stub (`agents/stub/`) so proofs spend no plan usage; it is refused unless `SESSIONS_STATE_DIR` points away from `tools/sessions/.state`. A side-by-side install runs its own isolated sessions instance: `SESSIONS_STATE_DIR`, `SESSIONS_DAEMON_PORT`, `SESSIONS_REPO_ROOTS`, `SESSIONS_HUB_PORT` (a dead port) and the stub flag.

**Life sync.** `life/` is edited live in the main checkout, so the daemon (`daemon/background/life_sync.py`) commits it as one `life: sync` commit every 10 minutes (first pass 60 s after start), and `sessions land` does the same right before landing, both under `.git/signal-main-checkout.lock` so they don't interleave. It never pushes. It leaves alone anything gitignored, Office and editor temp files (`~$*`), secret-looking names, media and archives, files over 5 MB, files changed in the last minute and `life/areas/job-search/` (the job runner commits that itself), and stands down mid-rebase or on a detached HEAD. `sessions life-sync --dry-run` lists what would be committed and skipped, and writes nothing. See `repos/life_sync/README.md`.

**Auto-close.** Every 5 minutes the daemon (`daemon/background/auto_close.py`) closes a manager that has been inactive for `[auto_close] inactive_hours` in `tools/sessions/sessions.toml` (default 2, 0 turns it off; copy `sessions.example.toml`; read again each pass) and has nothing open: not pinned or scratch, no approval, question, open wait or brief wait, and a clean worktree with no unlanded commits. The worktree and branch are kept, and the brief gets a `decision` whose undo resumes it. See `daemon/auto_close/README.md`.

`REPO` is a path, or a repo name or unique part of one.

## Development

```
uv run pytest
uv run ruff check src tests
uv run ruff format src tests
```

Tests mirror `src/claude_sessions/` and use a fake SDK client (or a fake agent adapter with no SDK), a fake approver and a fake hub, with no network. The Windows dialog and the real Claude CLI are tested by hand through the CLI.

**Named managers.** In Settings > Named managers the owner sets up managers to talk to directly: a name, a model, a folder and starting instructions. Each keeps one conversation, starts again with the next message after a stop or restart, and is never closed or moved to another model by itself. Agents can't open, switch, clear or remove one. See `src/claude_sessions/daemon/named/README.md`.

**Private jobs.** From the console's New manager form the owner can start one manager on a local model whose text stays on this PC (op `private_start`). See `src/claude_sessions/daemon/private/README.md`.
