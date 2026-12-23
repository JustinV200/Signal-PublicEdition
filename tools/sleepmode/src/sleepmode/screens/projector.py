"""split_projector: which display is the projector (kept on) and which displays get darkened."""

import logging
from collections.abc import Sequence

from signal_displays import Monitor

log = logging.getLogger(__name__)


def split_projector(
    monitors: Sequence[Monitor], name_match: str
) -> tuple[Monitor | None, list[Monitor]]:
    """Separate the projector from the other displays.

    The projector is only ever a display whose friendly or device name contains
    `name_match`: a second monitor nobody named is darkened like any other.

    Args:
        monitors: Every attached display.
        name_match: The projector's name match (sleepmode.config.projector_match);
            "" when none is configured.

    Returns:
        (projector or None, every other display).
    """
    needle = name_match.lower()
    for projector in monitors if needle else ():
        if needle in f"{projector.friendly_name}\n{projector.device_name}".lower():
            others = [m for m in monitors if m.device_name != projector.device_name]
            return projector, others
    log.info("no projector: nothing matches %r", name_match)
    return None, list(monitors)
