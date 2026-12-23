"""Caps the model of each whiteboard Claude start (board session, quick checks) at the ceiling.

run_model is the single seam the board session options and the one-shot options go
through. The ceiling is read at each call, so a lowered one applies to the next start.
"""

import logging
from pathlib import Path

from whiteboard.agent.models.model_ceiling import cap_model, ceiling_file_for

logger = logging.getLogger(__name__)

# The owner's model ceiling, in the main checkout (tests monkeypatch this).
CEILING_FILE = ceiling_file_for(Path(__file__))


def run_model(asked: str | None, what: str) -> str | None:
    """`asked` capped at the model ceiling; None means name no model (empty or "default").

    `what` names the caller in the log line ("board agent", "quick check").
    """
    capped = cap_model(asked, CEILING_FILE)
    if capped.words:
        logger.info("%s model: %s", what, capped.words)
    return capped.model
