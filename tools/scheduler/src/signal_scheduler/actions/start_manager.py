"""The start_manager action: a new manager on a repo, through the sessions daemon.

It goes through the daemon client's `create_manager` op (never `force`), so the
daemon's own usage guard and manager rules apply. The manager's first prompt is the
item's prompt in the same `[Signal schedule]` frame main gets. A refusal by the usage
guard is logged as skipped, not failed: it's the guard doing its job. The manager's model is
the item's, else config.toml's `[agents] model`, capped at the model ceiling (guards/).
"""

import logging
from pathlib import Path

from signal_scheduler.actions.prompt_main import compose_frame
from signal_scheduler.actions.runner import (
    ActionError,
    ActionSkipped,
    RunContext,
    RunOutcome,
    agent_link,
)
from signal_scheduler.actions.untrusted import origin_args, seal_prompt
from signal_scheduler.client import DaemonError
from signal_scheduler.config import load_settings
from signal_scheduler.guards import Capped, cap_model, ceiling_file_for

logger = logging.getLogger(__name__)

# Read per run (never cached) by cap_model; tests point it at a tmp file.
CEILING_FILE = ceiling_file_for(Path(__file__))
DEFAULT_MODEL = "default"
# The sessions daemon's usage-guard refusal starts with this (daemon/usage_guard/enforce.py).
USAGE_GUARD_PREFIX = "Usage guard:"


def run_start_manager(context: RunContext) -> RunOutcome:
    """Ask the sessions daemon for a manager with the framed prompt.

    Raises:
        ActionSkipped: The daemon's usage guard refused it.
        DaemonError: The daemon can't be reached or refused for another reason.
        ActionError: It gave no id for the new manager.
    """
    item, action = context.item, context.item["action"]
    args = {
        "repo": action["repo"],
        "prompt": seal_prompt(compose_frame(context)),
        "name": item.get("name") or f"schedule {item['id']}",
        **origin_args(context),
    }
    capped = _model_arg(action)
    if capped.model:
        args["model"] = capped.model
    try:
        manager = context.sessions.call("create_manager", args)
    except DaemonError as error:
        if str(error).startswith(USAGE_GUARD_PREFIX):
            raise ActionSkipped(f"the sessions daemon's usage guard said no: {error}") from error
        raise
    if not isinstance(manager, dict) or not isinstance(manager.get("id"), str):
        raise ActionError("the sessions daemon gave no id for the new manager")
    name = manager.get("name") if isinstance(manager.get("name"), str) else args["name"]
    started = f"started manager {manager['id']}"
    return RunOutcome(
        f"{started}; {capped.words}" if capped.words else started, agent_link(manager["id"], name)
    )


def _model_arg(action: dict) -> Capped:
    """The model to send: the item's, else the scheduler's setting, capped at the ceiling.

    "default" sends no model: the sessions daemon resolves and caps its own default.
    """
    asked = action.get("model") or _scheduler_model()
    if asked == DEFAULT_MODEL:
        return Capped(None, None)
    capped = cap_model(asked, CEILING_FILE)
    if capped.words:
        logger.info("scheduled manager model: %s", capped.words)
    return capped


def _scheduler_model() -> str:
    """config.toml's [agents] model, or "default" when the config can't be read."""
    try:
        return load_settings().agent_model
    except ValueError as error:
        logger.warning("scheduler config: %s; using the default model", error)
        return DEFAULT_MODEL


RUNNERS = {"start_manager": run_start_manager}
