"""Reads a session's saved subagents from `<project>/<session id>/subagents/`, for the agent tree.

Claude Code writes one `agent-<id>.meta.json` (type, description, the parent's
tool call id, finished) and one `agent-<id>.jsonl` log per subagent. A busy
session can hold hundreds, so everything is bounded: only the newest few
subagents, a tail of each log, a few steps each, and shortened step text.
"""

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from claude_sessions.repos.claude_projects import ENCODING, default_projects_dir
from claude_sessions.text import truncate

logger = logging.getLogger(__name__)

# Claude Code's names for a tool call that starts a subagent.
SUBAGENT_TOOLS = ("Agent", "Task")
# Subagents kept per session (newest by meta file time), so the tree stays under the IPC line cap.
MAX_SUBAGENTS = 20
# Steps kept per subagent (its newest).
MAX_SUBAGENT_STEPS = 10
# How much of the end of a log is read; the first, partly read line is dropped.
LOG_TAIL_BYTES = 256 * 1024
MAX_STEP_TEXT_CHARS = 400
MAX_TOOL_INPUT_CHARS = 120
SUBAGENTS_DIR = "subagents"
# Session ids are UUIDs; anything else must never reach the glob.
SESSION_ID_PATTERN = re.compile(r"[0-9A-Za-z_-]{1,64}")


@dataclass(frozen=True)
class SubagentTranscript:
    """One subagent's saved run.

    Attributes:
        tool_use_id: The parent's tool call that started it (the subagent's id in the tree).
        kind: Its agent type, e.g. "general-purpose".
        description: The task description the parent gave it.
        is_finished: True once Claude Code marked the run finished.
        steps: Its newest steps, oldest first, in shrink_step's shapes.
        modified_at: When its log last changed (epoch s); 0.0 when the log is missing.
    """

    tool_use_id: str
    kind: str
    description: str
    is_finished: bool
    steps: list[dict[str, Any]]
    modified_at: float


def shrink_step(step: dict[str, Any]) -> dict[str, Any]:
    """Shorten a step for the tree: cut text; a tool call keeps its name and a short input.

    Args:
        step: {"type": "message", "message_id", "text"} or
            {"type": "tool_use", "tool_use_id", "name", "input"}.

    Returns:
        The same shape with text cut and a tool call's input as a short string.
    """
    if step.get("type") == "tool_use":
        summary = truncate(json.dumps(step.get("input", {}), default=str), MAX_TOOL_INPUT_CHARS)
        return {**step, "input": summary}
    return {**step, "text": truncate(str(step.get("text", "")), MAX_STEP_TEXT_CHARS)}


def read_subagent_transcripts(
    session_id: str, projects_dir: Path | None = None
) -> list[SubagentTranscript]:
    """Read a session's newest saved subagents, so the tree shows them after a daemon restart.

    Args:
        session_id: The Claude session UUID; one that doesn't look like an id finds nothing.
        projects_dir: The transcripts folder (default: the configured one).

    Returns:
        Up to MAX_SUBAGENTS, oldest first. Unreadable subagents are skipped with a log.
    """
    if not SESSION_ID_PATTERN.fullmatch(session_id):
        return []
    root = projects_dir or default_projects_dir()
    metas = list(root.glob(f"*/{session_id}/{SUBAGENTS_DIR}/agent-*.meta.json"))
    found: list[SubagentTranscript] = []
    for meta_path in sorted(metas, key=_modified_time)[-MAX_SUBAGENTS:]:
        try:
            found.append(_read_one(meta_path))
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as error:
            logger.warning("Skipped unreadable subagent file %s: %s", meta_path, error)
    return found


def _modified_time(path: Path) -> float:
    """A file's modified time; 0 when it vanished, so it sorts as oldest."""
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _read_one(meta_path: Path) -> SubagentTranscript:
    """One subagent from its meta file and the tail of its log."""
    meta = json.loads(meta_path.read_text(encoding=ENCODING))
    log_path = meta_path.with_name(meta_path.name.removesuffix(".meta.json") + ".jsonl")
    return SubagentTranscript(
        tool_use_id=str(meta["toolUseId"]),
        kind=str(meta.get("agentType", "")),
        description=str(meta.get("description", "")),
        is_finished=bool(meta.get("finished", False)),
        steps=_read_steps(log_path),
        modified_at=_modified_time(log_path),
    )


def _read_steps(log_path: Path) -> list[dict[str, Any]]:
    """The newest steps in a subagent's log, from its last LOG_TAIL_BYTES only."""
    steps: list[dict[str, Any]] = []
    for line in _tail_lines(log_path):
        try:
            record = json.loads(line)
        except ValueError:
            continue  # A half-written last line, or a cut one; the rest still counts.
        if isinstance(record, dict) and record.get("type") == "assistant":
            steps.extend(_assistant_steps(record))
    return steps[-MAX_SUBAGENT_STEPS:]


def _tail_lines(log_path: Path) -> list[str]:
    """Whole lines from the last LOG_TAIL_BYTES of a file."""
    with log_path.open("rb") as log:
        size = log.seek(0, 2)
        log.seek(max(0, size - LOG_TAIL_BYTES))
        raw = log.read()
    lines = raw.decode(ENCODING, errors="replace").splitlines()
    return lines[1:] if size > LOG_TAIL_BYTES else lines  # The first line is probably cut.


def _assistant_steps(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Shrunk text and tool-call steps of one assistant line (thinking is skipped)."""
    message = record.get("message")
    blocks = message.get("content") if isinstance(message, dict) else None
    steps: list[dict[str, Any]] = []
    for block in blocks if isinstance(blocks, list) else []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text" and str(block.get("text", "")).strip():
            steps.append(
                shrink_step(
                    {"type": "message", "message_id": message.get("id"), "text": block["text"]}
                )
            )
        elif block.get("type") == "tool_use":
            tool = {
                "type": "tool_use",
                "tool_use_id": block["id"],
                "name": block["name"],
                "input": block.get("input", {}),
            }
            steps.append(shrink_step(tool))
    return steps
