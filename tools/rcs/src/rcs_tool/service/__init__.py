"""Public API of rcs_tool.service: the reads and status shared by the MCP server, CLI and daemon."""

from rcs_tool.service.heartbeat import daemon_running, write_heartbeat
from rcs_tool.service.reads import (
    DEFAULT_CONVERSATIONS,
    DEFAULT_MATCHES,
    DEFAULT_MESSAGES,
    ReadService,
    plain_status,
)
from rcs_tool.service.status import Health, check_health, status_report

__all__ = [
    "DEFAULT_CONVERSATIONS",
    "DEFAULT_MATCHES",
    "DEFAULT_MESSAGES",
    "Health",
    "ReadService",
    "check_health",
    "daemon_running",
    "plain_status",
    "status_report",
    "write_heartbeat",
]
