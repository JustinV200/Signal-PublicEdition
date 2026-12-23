"""Picks the model for one claude run: the configured one, capped at the model ceiling.

with_run_model is the single seam the three run launches (digest, reader, writer) go
through. The ceiling is read at each call, so lowering it applies to the next run.
"""

import dataclasses
import logging
from pathlib import Path

from mail_digest.claude import Lockdown
from mail_digest.models.config import load_models
from mail_digest.models.model_ceiling import cap_model, ceiling_file_for
from mail_digest.settings import MODELS_PATH

log = logging.getLogger(__name__)

# The owner's model ceiling, in the main checkout (tests monkeypatch this).
CEILING_FILE = ceiling_file_for(Path(__file__))


def with_run_model(lockdown: Lockdown, role: str) -> Lockdown:
    """`lockdown` with the model for `role` ("digest" or "checker"), capped at the ceiling.

    The model is None when the setting is "default" (no --model flag).
    """
    asked = getattr(load_models(MODELS_PATH), role)
    capped = cap_model(asked, CEILING_FILE)
    if capped.words:
        log.info("model: %s", capped.words)
    return dataclasses.replace(lockdown, model=capped.model)
