"""Which model each daemon-started agent runs on, and the model ceiling's clamp on it.

The owner's per-role choices live in `tools/sessions/models.toml` (gitignored; the
tracked models.example.toml shows the keys). A missing file or key keeps the default, and
a bad value is logged and replaced by its default: a typo must not stop a manager from
starting. The ceiling (model_ceiling.py) is read at every call, never cached.
"""

import json
import logging
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.config import TOOL_ROOT
from claude_sessions.models import ceiling_path
from claude_sessions.models.abliterated import swap_variant
from claude_sessions.models.choices import load_choices
from claude_sessions.models.model_ceiling import TIERS, Capped, cap_model, read_ceiling
from claude_sessions.models.ref import ModelRef, parse_ref
from claude_sessions.models.rules import Launch, check_launch, read_inputs

logger = logging.getLogger(__name__)

MODELS_FILE = TOOL_ROOT / "models.toml"
EXAMPLE_FILE = TOOL_ROOT / "models.example.toml"

DEFAULT_MANAGER_MODEL = "default"
DEFAULT_IMPLEMENTER_MODEL = "sonnet"
# An alias like "opus[1m]" or a full id like "claude-opus-5-5".
MODEL_NAME = re.compile(r"^[a-z0-9][a-z0-9.\-\[\]]{0,63}$")
NO_LIMIT_WORDS = "no limit"


@dataclass(frozen=True)
class RoleModels:
    """The model setting for each role.

    Attributes:
        manager: What a manager starts on when the request names none ("default" = Claude's pick).
        implementer: The model managers pass to their implementer subagents (a TIERS name).
    """

    manager: str = DEFAULT_MANAGER_MODEL
    implementer: str = DEFAULT_IMPLEMENTER_MODEL


def load_role_models(path: Path | None = None) -> RoleModels:
    """Read models.toml's [models] table; never raises (bad values keep their defaults)."""
    path = path or MODELS_FILE  # looked up per call so tests can point it at a tmp file
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return RoleModels()
    except (OSError, ValueError) as error:  # unreadable, not UTF-8, or bad TOML
        logger.warning("models.toml: can't read it (%s); using the defaults", error)
        return RoleModels()
    table = data.get("models", {})
    table = table if isinstance(table, dict) else {}
    defaults = RoleModels()
    return RoleModels(
        manager=_pick(table, "manager", defaults.manager, lambda v: bool(MODEL_NAME.match(v))),
        implementer=_pick(table, "implementer", defaults.implementer, lambda v: v in TIERS),
    )


def _pick(table: dict, key: str, default: str, is_valid: Callable[[str], bool]) -> str:
    """table[key] when it is a valid string, else `default` with a warning (none when absent)."""
    if key not in table:
        return default
    value = table[key]
    if isinstance(value, str) and is_valid(value):
        return value
    logger.warning("models.toml: models.%s isn't a usable model name; using %s", key, default)
    return default


@dataclass(frozen=True)
class Launched(Capped):
    """launch_model's result: also why another version was, or wasn't, used."""

    note: str | None = None


def launch_model(
    asked: str | None, is_manager: bool, *, role: str | None = None, job: str | None = None
) -> Launched:
    """The model a new agent starts on: the request's, else a manager's setting, then checked.

    Main (is_manager False) ignores the manager setting. Logs when the ceiling changed it.
    This is the only place a normal model is swapped for its abliterated version, so only a
    new agent gets it. `role` (a room's, or U7's "helper") and `job` (a helper's) say who
    asks; without a role it is a manager's or main's.

    Raises:
        ModelRefused: The rules don't allow it (rules.check_launch), or it isn't a usable name.
    """
    chosen = asked or (load_role_models().manager if is_manager else None)
    role = role or ("manager" if is_manager else "main")
    ref, note = swap_variant(parse_ref(chosen), role, job, load_choices().abliterated)
    capped = _checked(ref.stored, role)
    if capped.words:
        logger.info("new agent model: %s", capped.words)
    return Launched(capped.model, capped.words, note)


def cap_for_launch(model: str | None) -> Capped:
    """Check `model` for a restart, resume or live switch; no manager setting.

    Raises:
        ModelRefused: See launch_model.
    """
    return _checked(model, None)


def cap_claude(model: str | None) -> Capped:
    """The ceiling alone, for a name a running Claude agent uses: nothing is launched here."""
    return cap_model(model, ceiling_path.CEILING_FILE)


def _checked(model: str | None, role: str | None) -> Capped:
    """check_launch's result, with the model as records store it ("local/<id>")."""
    ref = parse_ref(model)
    capped = check_launch(Launch(ref, role), read_inputs())
    return Capped(ModelRef(ref.source, capped.model).stored, capped.words)


def is_ceiling_readable() -> bool:
    """False when the ceiling file is there but doesn't say what the ceiling is."""
    if ceiling_path.CEILING_FILE is None:
        return True
    try:
        highest = json.loads(ceiling_path.CEILING_FILE.read_bytes())["highest"]
    except FileNotFoundError:
        return True
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return False
    return highest is None or (isinstance(highest, str) and highest.strip().lower() in TIERS)


def ceiling_words() -> str:
    """The ceiling alias for a prompt, or "no limit"."""
    return read_ceiling(ceiling_path.CEILING_FILE) or NO_LIMIT_WORDS
