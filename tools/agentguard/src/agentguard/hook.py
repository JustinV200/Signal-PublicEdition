"""Claude Code PreToolUse hook for the Agent tool: require an explicit model, below the ceiling.

Run through `uv run --project tools/agentguard --frozen --no-sync python -I -m agentguard.hook`.
A general-purpose Agent call with no `model` inherits the parent's (Opus/Fable) model,
which burns usage on work managing.md says belongs to Sonnet. This hook denies it, and denies
a model above the owner's ceiling (see agentguard.model_ceiling).
Fails open: any error means exit 0 with no output, so a hook bug never blocks work.
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from agentguard.model_ceiling import TIERS, ceiling_file_for, model_tier, read_ceiling

# subagent_types that fall back to the parent's model when no `model` is given.
# Forks inherit on purpose, and custom types set their model in their own definition.
INHERITING_TYPES = {"", "general-purpose", "claude"}
# A fork inherits the parent, whose own start was already capped.
FORK_TYPE = "fork"
# A safe agent file name: no path separators, so a type can't reach outside the agents folder.
AGENT_TYPE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
INHERIT_VALUE = "inherit"
FRONTMATTER_FENCE = "---"
CEILING_FILE = ceiling_file_for(Path(__file__))

REASON = (
    'Pass a model: "sonnet" for implementers, "opus" for planners and reviewers '
    "(refdocs/agents/managing.md). Forks inherit the parent on purpose; "
    'use subagent_type "fork" for that.'
)
CEILING_REASON = (
    'The model ceiling is {ceiling} (Settings > Models, "Highest model agents may use"), '
    'so {model} isn\'t allowed. Pass model: "{ceiling}" instead and log that the rule '
    "wanted a higher model (refdocs/agents/managing.md)."
)


def definition_model(subagent_type: str, agents_dir: Path | None) -> str | None:
    """The `model:` in the project agent definition `subagent_type`, or None.

    None when there is no agents folder, the type isn't a plain name, the file can't be read,
    or the model is empty or `inherit`. Only the project's agents are looked up.
    """
    if agents_dir is None or not AGENT_TYPE.fullmatch(subagent_type):
        return None
    try:
        lines = (agents_dir / f"{subagent_type}.md").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != FRONTMATTER_FENCE:
        return None
    for line in lines[1:]:
        if line.strip() == FRONTMATTER_FENCE:
            break
        key, _, value = line.partition(":")
        if key.strip() == "model":
            model = value.strip(" \t'\"")
            return None if model in ("", INHERIT_VALUE) else model
    return None


def model_problem(
    tool_input: dict[str, Any], ceiling: str | None = None, agents_dir: Path | None = None
) -> str | None:
    """Return the reason to deny this Agent call, or None to allow it.

    Args:
        tool_input: The Agent tool's input (subagent_type, model, prompt, ...).
        ceiling: The highest model alias allowed (a TIERS key), or None for no limit.
        agents_dir: The project's .claude/agents folder, for a type's own model.
    """
    subagent_type = tool_input.get("subagent_type") or ""
    if subagent_type in INHERITING_TYPES and not tool_input.get("model"):
        return REASON
    if ceiling is None or subagent_type == FORK_TYPE:
        return None
    named = tool_input.get("model") or definition_model(subagent_type, agents_dir)
    if named and model_tier(named) > TIERS[ceiling]:
        return CEILING_REASON.format(ceiling=ceiling, model=named)
    return None


def main() -> int:
    """Hook entry point. Always returns 0; prints a deny decision only when denying."""
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace"))
        project = os.environ.get("CLAUDE_PROJECT_DIR")
        agents_dir = Path(project) / ".claude" / "agents" if project else None
        reason = model_problem(event["tool_input"], read_ceiling(CEILING_FILE), agents_dir)
        if reason:
            output = {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
            sys.stdout.write(json.dumps({"hookSpecificOutput": output}))
    except Exception:  # noqa: BLE001 - fail open: a hook bug must never block work
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
