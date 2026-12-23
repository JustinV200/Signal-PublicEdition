"""Reads the run models from mail-digest.toml (digest and checker), never raising.

A missing file or key keeps the default, and a bad value keeps that key's default with
a warning, because a typo in this file must not stop the digest.
"""

import logging
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from mail_digest.settings import CHECK_MODEL, MODEL, MODELS_PATH

log = logging.getLogger(__name__)

# An alias or id such as sonnet, opus[1m] or claude-opus-5-5.
MODEL_NAME = re.compile(r"^[a-z0-9][a-z0-9.\-\[\]]{0,63}$")


@dataclass(frozen=True)
class RunModels:
    """The model each kind of run asks for ("default" means name no model).

    Attributes:
        digest: The morning digest run.
        checker: The assignment checker's reader and writer runs.
    """

    digest: str
    checker: str


def load_models(path: Path = MODELS_PATH) -> RunModels:
    """The run models in `path`; the defaults for a missing file, key or bad value. Never raises."""
    defaults = {"digest": MODEL, "checker": CHECK_MODEL}
    try:
        table = tomllib.loads(path.read_text(encoding="utf-8")).get("models", {})
    except FileNotFoundError:
        return RunModels(**defaults)
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or a TOML error
        log.warning("%s: can't read it (%s); using the default models", path.name, error)
        return RunModels(**defaults)
    if not isinstance(table, dict):
        table = {}
    picked = {}
    for key, default in defaults.items():
        value = table.get(key, default)
        if not (isinstance(value, str) and MODEL_NAME.match(value)):
            log.warning("mail-digest.toml: models.%s isn't a model name; using %s", key, default)
            value = default
        picked[key] = value
    return RunModels(**picked)
