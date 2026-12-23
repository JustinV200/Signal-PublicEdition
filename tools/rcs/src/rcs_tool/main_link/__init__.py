"""Public API of rcs_tool.main_link: the owner's texts, `stop` and `new` go to main (spec 7.6)."""

from signal_brief import local_now

from rcs_tool.config import RcsConfig, StatePaths
from rcs_tool.main_link.client import DaemonClient, DaemonError
from rcs_tool.main_link.framing import MARKER, compose_text_message
from rcs_tool.main_link.link import (
    CLEARED_REPLY,
    STOPPED_REPLY,
    UNREACHABLE_REPLY,
    MainLink,
    Reply,
)
from rcs_tool.owner import mint_job


def build_main_link(config: RcsConfig, paths: StatePaths) -> MainLink:
    """The link `rcs daemon` uses: the real sessions daemon, job ids minted into `paths.jobs`."""
    return MainLink(DaemonClient(), lambda: mint_job(paths, config.owner, local_now()))


__all__ = [
    "CLEARED_REPLY",
    "MARKER",
    "STOPPED_REPLY",
    "UNREACHABLE_REPLY",
    "DaemonClient",
    "DaemonError",
    "MainLink",
    "Reply",
    "build_main_link",
    "compose_text_message",
]
