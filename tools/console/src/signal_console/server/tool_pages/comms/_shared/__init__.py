"""The comms group's shared server helpers: the CLI runner, the minute cache, untrusted-text
handling and small file reads. The leading `_` keeps discovery from treating this package as a
provider module. Providers import from here and from the frame only.
"""

from signal_console.server.tool_pages.comms._shared import cli
from signal_console.server.tool_pages.comms._shared.files import (
    iso_from_unix,
    mtime_iso,
    read_json,
    read_json_or_none,
    repo_path,
    tail,
    toml_value,
)
from signal_console.server.tool_pages.comms._shared.untrusted import (
    EMAIL_TAG,
    framed_json,
    shown,
    unwrap_email,
)
from signal_console.server.tool_pages.read_cache import READ_EVERY_S, MinuteCache

__all__ = [
    "EMAIL_TAG",
    "READ_EVERY_S",
    "MinuteCache",
    "cli",
    "framed_json",
    "iso_from_unix",
    "mtime_iso",
    "read_json",
    "read_json_or_none",
    "repo_path",
    "shown",
    "tail",
    "toml_value",
    "unwrap_email",
]
