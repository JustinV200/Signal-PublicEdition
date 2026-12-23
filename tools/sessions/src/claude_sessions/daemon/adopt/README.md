# daemon/adopt

Adopting a Claude Code session that is open in VS Code or a terminal, as a manager under main (spec 7.3).

- `SessionManager.adopt(pid, claude_session_id, prompt=None)` (the `adopt` op) finds the session in Claude Code's registry and refuses one whose `cwd` is outside the repo roots. It then wraps the session in a normal `ManagedSession` whose adapter is a `LiveAdapter`, so the tree, the queue, the event bus and voice notes work as for any manager. Without a `prompt`, the session gets `ADOPTED_NOTICE`. Adopting the same session again (after a stop or a daemon restart) reuses its record and agent id. A session that is already an agent here is refused.
- The `list_live` op lists open sessions that can be adopted. The daemon's own live agents are left out.
- Messages go to the session's inbox as a peer (`inbox.send_peer`). Replies are read from its transcript, one whole block at a time (plan D11, `tail.py`). Turn ends come from the registry status going busy, then idle (`turns.py`).
- A peer can't interrupt, compact, clear or change the mode: those raise `AdoptError`. The adopted `ManagedSession` has `can_control` false, so compact and clear are refused before anything is queued, and context management leaves it alone. Stop & send is refused the same way. Permission prompts stay in VS Code or the terminal.
- Takeover: once the session is closed there, `resume` swaps the record onto the normal adapter and the SDK resumes it, with token streaming. `resume` refuses any session the registry shows open in another process, because two writers fork the transcript.

## Files

- `registry.py`: `LiveSession`, `list_live_sessions`, `find_live_session`, `read_peer_token`, `live_summary`. These read `<config>/sessions/<pid>.json` and `<pid>.<sha256>.key`.
- `liveness.py`: `is_same_process(pid, proc_start)`. `procStart` is a Windows FILETIME, or on Linux the clock ticks since boot from `/proc/<pid>/stat`, checked on Ubuntu and Arch. psutil gives the process's creation time.
- `inbox.py`: `send_peer`. It uses a named pipe on Windows and a Unix socket on Linux.
- `tail.py`: `find_transcript`, `TranscriptTail`, `entry_events`.
- `turns.py`: `TurnTracker`.
- `live_agent.py`: `LiveAdoptedAgent`, which is the `AgentSession`, plus `LiveAdapter` and `ClaudeDirs`.
- `open_elsewhere.py`: `refuse_if_open_elsewhere`, which `resume` asks for Claude agents.
- `errors.py`: `AdoptError` and `AdoptInboxError`, both `SessionError`s, so the daemon reports them as refusals.

The registry and key files, `peerToken` and the message's `from` field are undocumented Claude Code internals. `peerProtocol` must be 1. Entries whose `sessionId` isn't a UUID, or whose inbox isn't a local named pipe (`\\.\pipe\...`, Windows) or an absolute socket path, are skipped.

When the session closes in VS Code or the terminal, the agent goes to error saying so, and `resume` takes it over. Turn ends wait for `TURN_END_QUIET_S` of idle polls with no new transcript output, since the status goes idle just before the last reply lands.

Known gap: the record doesn't store the live session's `pid` or `procStart`, only its Claude session id. A `/clear` in the live session while the daemon is down gives it a new session id, so re-adopting it makes a new agent and the old adopted record stays, stopped, pointing at the old transcript. Storing `pid`/`proc_start` on the record would let adopt find it again.

Depends on: `agents` (events, adapter types), `daemon.session` (`SessionError`), `repos` (`default_projects_dir`), and `psutil`.
