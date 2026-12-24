"""Model-facing text for main's agent-tree tools (spec 7.1, 7.2).

Main reads these: each says what the tool does, when to use it, what the
arguments mean and what comes back.
"""

LIST_TREE = """Show every agent: main, then its managers (oldest first), each with its subagents.

Use it first to reuse a manager that fits the job before creating one, to find an agent's
id, or to see who is busy, waiting on an approval or near a full context.

Returns JSON: {"main", "managers": [{"id", "name", "repo", "state", "worktree", "branch",
"current_task", "pending_approval", "queued_count", "ctx_pct", "subagents", ...}]}.
"owners_own": true marks a named manager: the owner's own, set up and talked to by them, never
yours to use unless they ask for it by name. "withheld" on a row means its text is hidden because
of room text. "waits_turn": true means throttled mode is on and enough agents work: it starts by
itself when another finishes, so don't restart it or create another in its place."""

CREATE_MANAGER = """Create a manager agent for one job in a repo. It starts work on prompt at once,
or when another agent finishes if the reply says "waits_turn": true.

Reuse a fitting manager from list_tree instead when there is one.

Args:
    repo: A repo path, or a repo name or unique part of one (see list_repos).
    prompt: The job, written as you would brief an orchestrator.
    name: Optional short label for the tree, e.g. "auth-fix".
    model: Optional model or alias, e.g. "sonnet" or "opus"; "" lets Signal pick from the owner's
        model settings and the usage left.
    size: How big the job is: "small", "normal" (default) or "hard".
    prefer: "local" when the owner says to use local models for this job, "best" when the owner
        says to use the best; else "".
    why: Optional short reason for the model (up to 200 characters), shown with its label.
    permission_mode: "default" (ask the owner about risky tool calls), "acceptEdits"
        (file edits in its folder run without asking; only when the owner asked) or "plan".
        bypassPermissions is never allowed.
    kind: "code" (default): its own git worktree and mgr/ branch; it lands and pushes. "life": a job
        that only edits life/ (the owner's notes: plans, to-dos, projects); no
        worktree, it works in the main checkout's life/ folder, because life/ is edited live there
        and a worktree's copy is stale. "read": no worktree and no edits (research, review).
        A job with both code and a life/ note is "code".
    scratch: A throwaway manager for drafting (a skill draft, an experiment): own worktree on a
        scratch/ branch that never commits, lands or pushes, and is deleted with it.
    force: Create it even when the 5-hour or weekly plan limit is near. Near a limit the call is
        refused and you are warned; set this only after the owner says to go on.

Returns JSON status: {"id", "repo", "state", "worktree", "branch", ...}.
If the reply has "room_mark", the manager can't use desktop control. For a job that needs it,
tell the owner to start the manager themselves from the console on the PC."""

MESSAGE_AGENT = """Send a message to an agent in the tree. If it is busy, the message queues and
is answered when its current turn ends; nothing is interrupted.
A manager marked "owners_own" in list_tree is the owner's own: leave it alone unless the owner
asks for it by name.

Args:
    id: The agent's id from list_tree.
    prompt: The message.

An agent that has read room text can't message main; it writes in its reply, and calls
report_progress with needs_owner true when it needs the owner.

Returns JSON status, plus "turn_id" (the message's turn) and "queued" (true when it waits)."""

STOP_AND_SEND = """Interrupt an agent's running turn and deliver this message next, ahead of its
queue. Use it to redirect an agent going the wrong way; otherwise prefer message_agent.
A manager marked "owners_own" in list_tree is the owner's own: leave it alone unless the owner
asks for it by name.

Args:
    id: The agent's id from list_tree.
    prompt: The message.

Returns JSON status, plus "turn_id" and "queued"."""

COMPACT_AGENT = """Compact an agent's context now, or right after its running turn.

Use it when an agent's ctx_pct (list_tree) is high but it should keep its history in summary.
A manager marked "owners_own" in list_tree is the owner's own: leave it alone unless the owner
asks for it by name.

Args:
    id: The agent's id from list_tree.

Returns JSON status, plus "turn_id" and "queued"."""

CLEAR_AGENT = """Clear an agent's context through a handoff doc: it writes the doc, its context
is cleared, and it continues from the doc. It keeps its id and place in the tree.

Use it when a job is done and it's a good point to reset. Main may pass its own id to clear
itself; ask the owner first when unsure.

Args:
    id: The agent's id from list_tree (main's own id is allowed).

Returns JSON status and the handoff doc's path."""

REMOVE_MANAGER = """Stop a manager and remove it from the tree. Main can't be removed.

Its worktree and branch are deleted only when clean and merged (a scratch manager's always, even
unmerged); otherwise they are kept and the result says why.

Args:
    id: The manager's id from list_tree.

Returns JSON: the removed agent, with "worktree": {"path", "removed", "reason"} when it had one."""

LIST_LIVE_SESSIONS = """List Claude Code sessions open elsewhere (VS Code, a terminal) that
adopt_session can take over. Agents already in the tree are left out.

Returns JSON: [{"pid", "claude_session_id", "cwd", "name", "status", "entrypoint"}]."""

ADOPT_SESSION = """Take over a Claude Code session open in VS Code or a terminal as a manager.
Only when the owner asked for it: the session leaves its window and continues in the daemon.

Give exactly one of pid and claude_session_id (from list_live_sessions). Its folder must be
inside a repo root.

Args:
    pid: The session's process id, or 0.
    claude_session_id: The session's Claude session id, or "".
    prompt: Optional first message; "" sends a short note that it was adopted.

Returns JSON status of the adopted agent."""
