"""The brief's optional settings file (tools/brief/brief.toml): how long a wait stays fresh.

Only `[stale] after_days` exists. The brief must never break over its config, so a
missing, unreadable, malformed or out-of-range file falls back to the default.
"""

import logging
import tomllib
from datetime import timedelta

from signal_brief.paths import BriefPaths

log = logging.getLogger(__name__)

DEFAULT_STALE_AFTER_DAYS = 14
MIN_STALE_AFTER_DAYS = 1
MAX_STALE_AFTER_DAYS = 365


def stale_after(paths: BriefPaths) -> timedelta:
    """How long an open wait goes untouched before it counts as stale.

    Args:
        paths: The state files (the config sits at `paths.config`).

    Returns:
        The configured `[stale] after_days`, or the default (14 days) when the file
        is missing, unreadable, bad TOML, or the value isn't an int in 1-365. A
        bad file is warned about without quoting its contents.
    """
    default = timedelta(days=DEFAULT_STALE_AFTER_DAYS)
    try:
        with paths.config.open("rb") as config_file:
            days = tomllib.load(config_file).get("stale", {}).get("after_days")
    except FileNotFoundError:
        return default
    except (OSError, ValueError, AttributeError) as error:  # ValueError: bad TOML or bytes
        log.warning("ignoring %s: %s", paths.config.name, type(error).__name__)
        return default
    if days is None:
        return default
    valid = isinstance(days, int) and not isinstance(days, bool)
    if not valid or not MIN_STALE_AFTER_DAYS <= days <= MAX_STALE_AFTER_DAYS:
        log.warning("ignoring stale.after_days in %s: not an int in 1-365", paths.config.name)
        return default
    return timedelta(days=days)
