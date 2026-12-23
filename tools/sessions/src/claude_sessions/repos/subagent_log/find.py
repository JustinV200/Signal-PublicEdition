"""find_subagent_log: locates one subagent's full log in Claude Code's own project files.

The log is `<project>/<claude session id>/subagents/agent-<id>.jsonl`, found through its
`agent-<id>.meta.json`, whose `toolUseId` equals the subagent's id in the tree. Both ids are
checked before they reach the glob, so nothing outside the projects folder can be named.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.claude_projects import ENCODING, default_projects_dir
from claude_sessions.repos.subagent_transcripts import SESSION_ID_PATTERN, SUBAGENTS_DIR

logger = logging.getLogger(__name__)

# Tool call ids ("toolu_...") have the same safe alphabet and size as session ids.
SUB_ID_PATTERN = SESSION_ID_PATTERN
META_SUFFIX = ".meta.json"


@dataclass(frozen=True)
class SubagentLog:
    """One subagent's log file and what its meta file says about it.

    Attributes:
        path: The `.jsonl` log.
        kind: Its agent type.
        description: The task description the parent gave it.
        is_finished: Whether Claude Code marked the run finished.
    """

    path: Path
    kind: str
    description: str
    is_finished: bool


def find_subagent_log(
    session_id: str, tool_use_id: str, projects_dir: Path | None = None
) -> SubagentLog | None:
    """Find the log of the subagent started by a parent's tool call.

    Args:
        session_id: The parent's Claude session UUID.
        tool_use_id: The tool call id that started the subagent (its tree id).
        projects_dir: The transcripts folder (default: the configured one).

    Returns:
        The log, or None when either id is malformed or no readable log matches.
    """
    if not SESSION_ID_PATTERN.fullmatch(session_id) or not SUB_ID_PATTERN.fullmatch(tool_use_id):
        return None
    root = projects_dir or default_projects_dir()
    for meta_path in root.glob(f"*/{session_id}/{SUBAGENTS_DIR}/agent-*{META_SUFFIX}"):
        try:
            meta = json.loads(meta_path.read_text(encoding=ENCODING))
            if str(meta["toolUseId"]) != tool_use_id:
                continue
            log_path = meta_path.with_name(meta_path.name.removesuffix(META_SUFFIX) + ".jsonl")
            if not log_path.is_file():
                return None
            return SubagentLog(
                log_path,
                str(meta.get("agentType", "")),
                str(meta.get("description", "")),
                bool(meta.get("finished", False)),
            )
        except (OSError, ValueError, KeyError, TypeError) as error:
            logger.warning("Skipped unreadable subagent meta %s: %s", meta_path, error)
    return None
