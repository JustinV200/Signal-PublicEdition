"""The brief side of auto-close: reading open brief waits, and the entry logged for each close.

Both run the brief tool's own CLI as a process, so the sessions tool stays standalone.
"""

import asyncio
import json
import logging
import os

from claude_sessions.approvals import (
    BRIEF_COMMAND,
    MAX_DETAIL_CHARS,
    MAX_TITLE_CHARS,
    clean_brief_text,
)

logger = logging.getLogger(__name__)

TIMEOUT_S = 30.0
RESUME_PROMPT = (
    "You were closed automatically while inactive, and the owner reopened you. "
    "Check list_tree and carry on."
)


async def read_brief_waits() -> dict[str, int] | None:
    """Open brief waits per logging agent id, from `brief waits --json`.

    Returns:
        {agent id: count}, or None when the brief couldn't be read (the caller closes nothing).
    """
    try:
        process = await asyncio.create_subprocess_exec(
            *BRIEF_COMMAND, "waits", "--json",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env={**os.environ, "PYTHONUTF8": "1"},
        )  # fmt: skip
        try:
            async with asyncio.timeout(TIMEOUT_S):
                stdout, stderr = await process.communicate()
        except TimeoutError:
            process.kill()
            raise
        if process.returncode != 0:
            raise RuntimeError(stderr.decode("utf-8", "replace").strip())
        counts: dict[str, int] = {}
        for wait in json.loads(stdout.decode("utf-8")):
            counts[wait["logger"]] = counts.get(wait["logger"], 0) + 1
    except Exception:
        logger.exception("Couldn't read the brief's open waits; closing nothing this pass")
        return None
    return counts


def close_entry_argv(name: str, agent_id: str, claude_session_id: str, hours: float) -> list[str]:
    """The `brief log` command for one close: a low-priority decision with a working undo.

    Args:
        name: The manager's name.
        agent_id: Its daemon id (named in the detail).
        claude_session_id: What `resume_session` needs to bring it back.
        hours: The inactivity threshold that applied.

    Returns:
        argv for `run_brief_command`.
    """
    title = clean_brief_text(f"Closed manager {name} after {hours:g} h inactive", MAX_TITLE_CHARS)
    detail = clean_brief_text(
        f"{agent_id}: nothing was open; its worktree and branch are kept.", MAX_DETAIL_CHARS
    )
    undo = {
        "tool": "mcp__sessions__resume_session",
        "args": {"claude_session_id": claude_session_id, "prompt": RESUME_PROMPT},
    }
    return [
        *BRIEF_COMMAND, "log", "decision", title, "--detail", detail,
        "--undo", json.dumps(undo), "--priority", "low", "--source", "sessions",
    ]  # fmt: skip
