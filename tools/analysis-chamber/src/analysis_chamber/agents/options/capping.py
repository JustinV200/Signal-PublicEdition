"""The model every chamber session starts on: the configured model capped at the ceiling.

run_model is the single seam for the role options (base.py) and the nested fetch sessions
(roles.py: default_io, and SdkSignup in lead_options).
The ceiling is read at each call, so lowering it applies to
the next session the chamber starts.
"""

import logging
from pathlib import Path

from analysis_chamber.agents.options.model_ceiling import cap_model, ceiling_file_for

log = logging.getLogger(__name__)

# The owner's model ceiling, in the main checkout (tests monkeypatch this).
CEILING_FILE = ceiling_file_for(Path(__file__))


def run_model(asked: str) -> str | None:
    """`asked` capped at the model ceiling; None means name no model ("default").

    Logs what the ceiling changed.
    """
    capped = cap_model(asked, CEILING_FILE)
    if capped.words:
        log.info("model: %s", capped.words)
    return capped.model
