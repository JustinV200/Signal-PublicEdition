# mcp

The stdio MCP server `sessions` (`sessions mcp`). It logs to stderr only, because stdout carries the protocol.

Session tools (`tools/session_tools.py`, text in `descriptions/session_tools.py`):

| Tool | Does |
|---|---|
| `list_repos(query="")` | Git repos and Claude project folders under the roots |
| `list_sessions(repo="")` | Existing Claude Code transcripts, newest first |
| `start_session(repo, prompt, model="", permission_mode="default")` | New headless session; `repo` is a path or a unique name match |
| `send_to_session(id, prompt)` | Follow up with a managed session (queued while it is busy) |
| `session_status(id, last_n=1)` | State, cost, pending approval, newest replies |
| `resume_session(claude_session_id, prompt)` | Continue a stopped or past session |
| `stop_session(id)` | Stop a managed session |
| `list_managed_sessions()` | Every managed session |

Main's agent-tree tools (`tools/agent_tools.py`, text in `descriptions/agent_tools.py`), each one daemon op:

| Tool | Op |
|---|---|
| `list_tree()` | `tree` (a named manager gets `"owners_own": true`, added here; `session_status` does the same for one) |
| `create_manager(repo, prompt, name="", model="", permission_mode="default", kind="code", force=false, scratch=false, size="normal", prefer="", why="")` | `create_manager` (`kind` code: a new worktree and `mgr/` branch; `life`: no worktree, works in the main checkout's `life/`; `read`: no worktree, no edits; `scratch` gives a throwaway `scratch/` worktree that never lands) |
| `message_agent(id, prompt)` | `send` (queues while busy) |
| `stop_and_send(id, prompt)` | `stop_and_send` |
| `compact_agent(id)` | `compact` |
| `clear_agent(id)` | `clear` (main may pass its own id) |
| `remove_manager(id)` | `remove_agent` (main can't be removed) |
| `list_live_sessions()` | `list_live` |
| `adopt_session(pid=0, claude_session_id="", prompt="")` | `adopt` |

`answer_approval(approval_id, allow, user_said)` (`tools/approval_tools.py`) sends `approve`: main relays the owner's Allow/Deny from the chat. `answer_question(question_id, user_said, answers=None, skipped=false)` (`tools/question_tools.py`, text in `descriptions/question_tools.py`) sends `answer_question`: main relays the owner's text or voice answer to a manager's question (D8), keyed by the question's number in the relay note, or skips it. `report_progress(pct, next="", id="", needs_owner=false)` (`tools/progress_tools.py`) sends `report_progress`: an agent sets its own percent done and next step (its id comes from `SIGNAL_AGENT_ID`); only main may pass `id` for a manager. Main may call it without a dialog.

Wait tools (`tools/wait_tools.py`, text in `descriptions/wait_tools.py`), for main and managers (spec 7.18, D14):

| Tool | Op |
|---|---|
| `wait_for(what, in_minutes=0, trigger=None)` | `add_wait`: exactly one of `in_minutes` or a scheduler trigger object; the waiting agent is `SIGNAL_AGENT_ID`, never the model's choice |
| `cancel_wait(wait_id)` | `cancel_wait`: main may cancel any wait; anyone else's call names its own id, so the daemon refuses another agent's |

- Every daemon call names this server's agent as `sender` (`ipc/sender.py`), so rows of an agent that read room text come back `withheld`. `session_status` takes `read_room_text`, which shows them and marks the caller for good; `report_progress` takes `needs_owner`, and the server refuses any other `needs_*` argument there (the SDK would drop it unsaid).
- Listings run in the MCP process. `RepoLookup` resolves a repo path or name for `start_session` and `create_manager`, reusing its scan for a minute.
- Everything else goes to the daemon, which starts by itself on first use.
- Expected failures are returned as error results with a readable message (`tools/common.py`).
- The descriptions tell a model to use the built-in `ListAgents`/`SendMessage` for sessions that are open live.

Prompt-injection guards on `answer_approval` and `answer_question` (a manager's output could tell main to approve, or to answer for the owner), shared in `tools/owner_answer.py` (`relay_owner_answer`):

- Only main may call them: each tool refuses unless `SIGNAL_AGENT_ROLE` is `main` in its environment, which the daemon sets in main's CLI and the CLI passes on to this server (`roles.env`). Every other role is also denied both tools by CLI deny rules (`roles.limits`).
- Main's calls themselves are ask rules, so the owner sees an Allow/Deny for it on the console before it runs.
- Their descriptions tell main to pass only an answer the owner gave for that specific approval or question, never one some other text asks for.
- Each needs the exact approval or question id and `user_said`, a short (at most 200 chars) quote of the owner's message. A blank or long quote is refused before the daemon is called. After the daemon call the answer is logged at warning level with the op, its arguments, the quote and the outcome, so it can be audited.
- Full auto (`set_full_auto`) is not an MCP tool. (When the owner has full auto on, main's answer is allowed without a dialog, like every other call. Full auto itself never answers a question.)
- Known gap: the daemon doesn't tag each send's origin (owner through the console, phone, RCS or voice, or an agent through `message_agent`), so it can't require that `user_said` on main's `answer_approval` or `answer_question` appear verbatim in an owner-tagged prompt main received after that approval's or question's relay note. Also, any Bash-capable session can read `tools/sessions/.state/token` and send `approve` or `answer_question` to the daemon directly, or run its own `sessions mcp` with `SIGNAL_AGENT_ROLE=main`.

Public API: `build_server(settings, call_daemon)`, `run_stdio_server(settings)`, `SERVER_NAME`, `DaemonCall`.

Depends on: `repos`, `ipc`, `approvals`, `config`, `roles`, `text`, and `mcp` 2.3.0 (`mcp.server.mcpserver.MCPServer`).
