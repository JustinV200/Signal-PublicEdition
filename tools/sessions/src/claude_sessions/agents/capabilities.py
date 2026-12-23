"""The six-item minimum an agent adapter must provide (spec 7.17), and the check that refuses one.

An adapter declares the capabilities it has; the daemon refuses any adapter
missing one, with a reason naming what's missing (the Settings page shows it).
"""

from collections.abc import Iterable
from enum import StrEnum


class Capability(StrEnum):
    """One item of the six-item minimum. Values are what a refusal reason shows."""

    RESUMABLE_SESSIONS = "resumable multi-turn sessions"
    STREAMING = "streaming output"
    MCP_TOOLS = "MCP tool use"
    APPROVAL_CONTROL = "approval control"
    CONTEXT_CONTROL = "compaction, clear or context usage"
    INTERRUPTS = "interrupts"


REQUIRED_CAPABILITIES = frozenset(Capability)


class AdapterRefusedError(Exception):
    """An adapter lacks part of the minimum; str(error) is the reason."""


def require_capabilities(agent_name: str, capabilities: Iterable[Capability]) -> None:
    """Refuse an adapter that lacks any required capability.

    Args:
        agent_name: The adapter's name, for the reason.
        capabilities: What the adapter declares.

    Raises:
        AdapterRefusedError: Something required is missing; the message lists it.
    """
    declared = set(capabilities)
    missing = [capability.value for capability in Capability if capability not in declared]
    if missing:
        raise AdapterRefusedError(
            f"Agent '{agent_name}' can't be used: it doesn't support {', '.join(missing)}."
        )
