"""Model-facing text for the original session tools (start, send, status, resume and listings).

Each says what the tool does, when to use it (and when to use Claude Code's
built-in ListAgents/SendMessage instead), what the arguments mean and what
comes back.
"""

from claude_sessions.mcp.descriptions.server import LIVE_SESSIONS_NOTE

LIST_REPOS = """List the owner's local repos under the configured repo roots: git repos,
plus folders where Claude Code has already run (is_git false), such as a project folder holding
a repo one level down.

Use it to find the repo name or path to pass to start_session or list_sessions.

Args:
    query: Optional case-insensitive filter on repo name or path; "" lists all.

Returns JSON: [{"name", "path", "is_git"}], sorted by name."""

LIST_SESSIONS = f"""List existing Claude Code sessions (from ~/.claude/projects), newest first.

Use it to find a past session to continue with resume_session, e.g. "pick up where I left
off in webshop". Covers every session ever run, managed or not.

Args:
    repo: A repo path or unique name match; "" lists the newest sessions across all repos.

Returns JSON: [{{"session_id", "last_modified", "first_prompt", "title", "cwd"}}], at most 20
(cwd only when repo is ""; null fields are left out).
{LIVE_SESSIONS_NOTE}"""

START_SESSION = f"""Start a new headless Claude Code session in a local repo with a first prompt.

Use it to delegate a task to a separate Claude Code session working in another repo. It
returns at once with the session's id while the session works in the background; check
on it with session_status (the voice hub also announces when the turn finishes).

Args:
    repo: A repo path, or a repo name or unique part of one (see list_repos).
    prompt: The task, written as you would type it into Claude Code there.
    model: Optional model or alias, e.g. "sonnet" or "opus"; "" uses the owner's default.
    permission_mode: "default" (ask the owner about risky tool calls), "acceptEdits"
        or "plan" (read-only planning). acceptEdits runs file edits, the Bash commands
        mkdir, touch, rm, rmdir, mv, cp and sed, AND the PowerShell cmdlets Set-Content,
        Add-Content, Clear-Content and Remove-Item (and their aliases) on paths inside
        the repo without asking, so it can delete or overwrite files unapproved; other
        calls still ask. Use it only when the owner
        asked for it. bypassPermissions is never allowed.

Returns JSON status: {{"id", "repo", "state", "claude_session_id", ...}}.
{LIVE_SESSIONS_NOTE}"""

SEND_TO_SESSION = f"""Send a follow-up prompt to a running managed session.

An idle session (or one in "error" while still live) gets the prompt at once. A busy
session queues it and answers it when its current turn ends. A stopped session must be
continued with resume_session instead.

Args:
    id: The managed session id from start_session or list_managed_sessions.
    prompt: The next user message.

An agent that has read room text can't message main; it writes in its reply, and calls
report_progress with needs_owner true when it needs the owner.

Returns JSON status, plus "turn_id" (the prompt's turn) and "queued" (true when it waits).
{LIVE_SESSIONS_NOTE}"""

SESSION_STATUS = """Check on a managed session: its state, cost and newest replies.

States: "working" (running a turn), "awaiting_permission" (a tool call waits for the
owner's dialog; pending_approval says which), "asking" (an AskUserQuestion waits for
the owner's answer), "idle" (turn done; send more), "error"
(see error), "stopped" (no process; resume_session continues it).
"owners_own": true marks a named manager, the owner's own: never yours to use unless they
ask for it by name.

Args:
    id: The managed session id.
    last_n: How many of the newest assistant texts to include (0-10, default 1).
    read_room_text: Leave it off. For an agent that has read room text, true shows what it
        wrote and marks you too, for good: you and every manager you create after that can
        never use desktop control. Only when the owner asks you to read it.

Returns JSON status with last_texts oldest first; null fields are left out."""

RESUME_SESSION = f"""Continue an existing Claude Code session headlessly with a new prompt.

Use it for a managed session that is stopped (after stop_session or a daemon restart), or
to adopt any past session from list_sessions. It runs in the folder the session ran in,
with its full history. Don't resume a session that is still open elsewhere: two writers
on one transcript conflict.

Args:
    claude_session_id: A Claude session id from list_sessions, or a managed id.
    prompt: The user message to continue with.

Returns JSON status (state "working").
{LIVE_SESSIONS_NOTE}"""

STOP_SESSION = """Stop a managed session's Claude Code process.

Use it when the session's work is done or should be abandoned. Its transcript stays, and
resume_session can continue it later.
A manager marked "owners_own" in list_tree is the owner's own: leave it alone unless the owner
asks for it by name.

Args:
    id: The managed session id.

Returns JSON status (state "stopped")."""

LIST_MANAGED_SESSIONS = f"""List the sessions this daemon manages, newest first: the 10 newest
plus any older one that is still live.

Use it to find a managed session's id, or to see what is still running.

Returns JSON: [{{"id", "repo", "state", "is_live", "claude_session_id", "cost_usd", ...}}].
"withheld" on a row means its text is hidden because of room text.
{LIVE_SESSIONS_NOTE}"""
