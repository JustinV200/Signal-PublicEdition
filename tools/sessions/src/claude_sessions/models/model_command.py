"""cap_model_command: stops a "/model <name>" prompt from going above the model ceiling.

Claude Code runs a "/model X" prompt as its own model command, which goes around
set_model's cap. ClaudeSession.send passes every prompt through here first.
"""

import logging
import re

from claude_sessions.models.role_models import cap_claude

logger = logging.getLogger(__name__)

# The first word is /model: any case, leading blanks allowed ("/models" doesn't count).
MODEL_COMMAND = re.compile(r"^\s*/model(?=\s|$)", re.IGNORECASE)


def cap_model_command(prompt: str) -> str:
    """`prompt`, or "/model <ceiling>" when it is a /model command naming a model above the ceiling.

    Only a prompt whose first word is /model counts. Its first argument is the
    model asked for. Anything after that is dropped when the ceiling changes the
    model (the CLI would read it as part of the name). A bare "/model" and a
    model within the ceiling pass through unchanged. Unknown names and "default"
    count as the top tier (cap_claude), so they are capped too.

    Args:
        prompt: The user message about to be sent.

    Returns:
        The prompt, or the capped command.
    """
    match = MODEL_COMMAND.match(prompt)
    if match is None:
        return prompt
    args = prompt[match.end() :].split()
    if not args:
        return prompt
    capped = cap_claude(args[0])
    if capped.words is None:
        return prompt
    logger.warning("a /model prompt %s", capped.words)
    return f"/model {capped.model}"
