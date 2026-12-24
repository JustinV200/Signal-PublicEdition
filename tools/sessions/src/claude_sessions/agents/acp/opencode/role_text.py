"""role_text: what a local agent is told: its role, and how OpenCode's tools differ."""

from claude_sessions.roles import role_prompt

TOOLS_TEXT = (
    "To search files, run plain `rg` in the shell; it skips hidden files. There is no grep "
    "tool. Never name `.env` or another secret file in a command, not even to leave it out: "
    "the command is refused. A command is stopped after 2 minutes; for tests and builds "
    "pass `timeout` in milliseconds, at most 600000. Never use `background`. "
    "ls, cat, head, tail, wc, grep and rg run without asking the owner when they read files in "
    "this folder and are typed alone: one command, no pipe, no redirect."
)


# Instead of the role prompt, which is about Signal's tools and landing work.
PRIVATE_TEXT = (
    "This is a private job: you work alone, in this folder only. You have no helpers and no "
    "Signal tools. Never push or land anything."
)


def role_text(
    role: str | None,
    agent_id: str,
    is_private: bool = False,
    listed: str = "",
    instructions: str | None = None,
) -> str:
    """The agent's role prompt with the owner's instructions, when its role has one (a private
    job's own text instead), then TOOLS_TEXT and what it is told of the owner's read-only
    commands."""
    about = PRIVATE_TEXT if is_private else role_prompt(role, agent_id, instructions)
    return "\n\n".join(filter(None, (about, TOOLS_TEXT, listed))) + "\n"
