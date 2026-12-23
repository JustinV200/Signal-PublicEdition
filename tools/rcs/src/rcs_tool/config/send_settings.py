"""SendSettings: rcs.toml [send], the switch and limits for texting other people (DESIGN.md 6.3).

Off by default: the rcs MCP server is in every session's .mcp.json, so
rcs_send and rcs_send_new refuse everything until the owner sets
`[send] enabled = true` themselves.
"""

from dataclasses import dataclass

from rcs_tool.config.values import read_bool, read_number

DEFAULT_MAX_PER_HOUR = 20
DEFAULT_MAX_PER_CONVERSATION_PER_HOUR = 5
# (low, high) bounds for the caps.
PER_HOUR_RANGE = (1.0, 600.0)
SEND_KEYS = frozenset({"enabled", "confirm", "max_per_hour", "max_per_conversation_per_hour"})


@dataclass(frozen=True)
class SendSettings:
    """Texting other people.

    Attributes:
        enabled: Master switch; while False both send tools refuse.
        confirm: Ask in the signal_confirm Allow/Deny dialog before each send.
        max_per_hour: Sends an hour across all conversations.
        max_per_conversation_per_hour: Sends an hour to any one conversation.
    """

    enabled: bool = False
    confirm: bool = False
    max_per_hour: int = DEFAULT_MAX_PER_HOUR
    max_per_conversation_per_hour: int = DEFAULT_MAX_PER_CONVERSATION_PER_HOUR


def parse_send(table: dict) -> SendSettings:
    """The [send] table (unknown keys already refused) as SendSettings.

    Raises:
        ConfigError: A value has the wrong type or is out of range.
    """
    return SendSettings(
        enabled=read_bool(table, "enabled", False),
        confirm=read_bool(table, "confirm", False),
        max_per_hour=int(read_number(table, "max_per_hour", DEFAULT_MAX_PER_HOUR, PER_HOUR_RANGE)),
        max_per_conversation_per_hour=int(
            read_number(
                table,
                "max_per_conversation_per_hour",
                DEFAULT_MAX_PER_CONVERSATION_PER_HOUR,
                PER_HOUR_RANGE,
            )
        ),
    )
