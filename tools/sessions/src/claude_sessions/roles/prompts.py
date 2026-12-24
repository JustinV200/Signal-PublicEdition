"""role_prompt: the system-prompt text appended for main and for managers (spec 7.1, 7.2).

The texts are main_prompt.md and manager_prompt.md beside this file, shipped as
package data. They're appended to Claude Code's own system prompt, so a role
keeps every normal behaviour and adds its own rules. Adopted sessions are the
owner's own and get nothing appended.
"""

from importlib.resources import files

from claude_sessions.config import REPO_ROOT, TOOL_ROOT
from claude_sessions.models import (
    NothingAllowed,
    PickInputs,
    Source,
    cap_claude,
    ceiling_words,
    has_other_sources,
    load_role_models,
    pick,
    read_inputs,
)
from claude_sessions.models.model_ceiling import TIERS
from claude_sessions.roles.limits import (
    MAIN_ROLE,
    MANAGER_ROLE,
    ROOM_AGENT_ROLE,
    ROOM_REQUEST_ROLE,
)

PROMPT_FILES = {
    MAIN_ROLE: "main_prompt.md",
    MANAGER_ROLE: "manager_prompt.md",
    ROOM_AGENT_ROLE: "room_agent_prompt.md",
    ROOM_REQUEST_ROLE: "room_request_prompt.md",
}

HELPERS_FILE = "helpers_prompt.md"

# Placeholders in the prompt files. str.replace, not str.format: the texts hold braces.
AGENT_ID_PLACEHOLDER = "{agent_id}"
SESSIONS_PROJECT_PLACEHOLDER = "{sessions_project}"
LIFE_DIR_PLACEHOLDER = "{life_dir}"
IMPLEMENTER_MODEL_PLACEHOLDER = "{implementer_model}"
MODEL_CEILING_PLACEHOLDER = "{model_ceiling}"
HELPERS_PLACEHOLDER = "{helpers}"

# Before the owner's own instructions for a manager they set up by name.
OWNER_SET_UP_TEXT = (
    "\n\n# Your owner set you up\n\n"
    "You are a lasting manager the owner set up and talks to directly. You have no single job "
    "from main: wait for the owner's messages and answer them. Only report progress on work "
    "that takes several steps. Where the owner's instructions below differ from the text above, "
    "they win.\n\n"
)


def role_prompt(
    role: str | None, agent_id: str | None, instructions: str | None = None
) -> str | None:
    """The text to append to a role's system prompt.

    Args:
        role: "main", "manager", "adopted", or None.
        agent_id: The agent's managed id, written into the text so it can name itself.
        instructions: The owner's own text for a named manager; None for any other agent.

    Returns:
        The prompt, or None for a role without one.

    Raises:
        OSError: The prompt file is missing from the package (a broken install).
    """
    file_name = PROMPT_FILES.get(role or "")
    if file_name is None:
        return None
    text = files(__package__).joinpath(file_name).read_text(encoding="utf-8")
    text = (
        text.replace(AGENT_ID_PLACEHOLDER, agent_id or "unknown")
        .replace(SESSIONS_PROJECT_PLACEHOLDER, str(TOOL_ROOT))
        .replace(LIFE_DIR_PLACEHOLDER, str(REPO_ROOT / "life"))
        .replace(IMPLEMENTER_MODEL_PLACEHOLDER, _implementer_model())
        .replace(MODEL_CEILING_PLACEHOLDER, ceiling_words())
        .replace(HELPERS_PLACEHOLDER, _helpers())
    )
    if role != MANAGER_ROLE or instructions is None:
        return text
    # After the placeholders, so braces in the owner's text stay as typed.
    return f"{text}{OWNER_SET_UP_TEXT}{instructions}"


def _helpers() -> str:
    """The manager's section on helpers; empty while only Claude is on (read at each launch)."""
    if not has_other_sources():
        return ""
    return files(__package__).joinpath(HELPERS_FILE).read_text(encoding="utf-8")


def _implementer_model() -> str:
    """Claude's pick for normal building, capped at the ceiling (read at each launch).

    The owner's implementer setting until Style or an Advanced pick says otherwise; usage
    isn't read here. Subagents take aliases only, so any other pick keeps the setting.
    """
    setting = load_role_models().implementer
    try:
        ref = pick("building", "normal", "", PickInputs(read_inputs(), setting)).ref
    except NothingAllowed:  # Claude is off: the manager reading this has no subagents anyway.
        return cap_claude(setting).model or ""
    name = ref.model if ref.source is Source.CLAUDE and ref.model in TIERS else setting
    return cap_claude(name).model or ""
