"""[models]: which Claude model each agent role runs on, and the per-call wall-clock timeout.

Model values go straight to the Agent SDK's `model` option, so a CLI alias ("haiku",
"sonnet", "opus", which track the latest of each tier) or a full model id both work.
"default" lets Claude Code pick. Every call is capped at the model ceiling (agents.runtime.runner),
so a model above it runs on the ceiling model. Applies after the desk restarts.
"""

from dataclasses import dataclass
from typing import Any

from trading_desk.config.checks import ConfigError, integer, reject_unknown, string

# Shorter than this can't fit even a small Opus answer; the CLI takes a few seconds to start.
MIN_CALL_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class Models:
    """Model per agent role (spec 7.5-7.7, 7.16) and the per-call timeout (spikes.md section 5).

    Attributes:
        triage: Flag triage (spec 7.5).
        decider: Trade decider (spec 7.6).
        reviewer: Fresh-context order reviewer (spec 7.16).
        research: Pre-market web research agent (spec 7.7; agents.research).
        call_timeout_seconds: Wall-clock cap on one model call, so a CLI that waits out a
            usage limit can't block the desk for hours.
    """

    triage: str = "haiku"
    decider: str = "opus"
    reviewer: str = "opus"
    research: str = "opus"
    call_timeout_seconds: int = 300


def parse_models(raw: dict[str, Any]) -> Models:
    """[models] over the defaults. Raises ConfigError on unknown keys or bad values."""
    reject_unknown(raw, Models.__dataclass_fields__, "models")
    values: dict[str, Any] = {}
    for name, default in vars(Models()).items():
        where = f"models.{name}"
        value = raw.get(name, default)
        if name == "call_timeout_seconds":
            values[name] = integer(value, where, MIN_CALL_TIMEOUT_SECONDS)
            continue
        model = string(value, where).strip()
        if not model:
            raise ConfigError(f"config: {where} must be a model alias or id, got {value!r}")
        values[name] = model
    return Models(**values)
