"""The "named" map of agents.json: which of the owner's named managers each agent is."""

from claude_sessions.daemon.session.record import SessionRecord

NAMED_KEY = "named"


def named_map(records: list[SessionRecord]) -> dict[str, str]:
    """The map to save: agent id to the setup's id."""
    return {r.id: r.named for r in records if r.named is not None}


def load_named(records: list[SessionRecord], data: dict) -> None:
    """Put the saved setup ids back on their records; anything but text is dropped.

    Args:
        records: The loaded records; changed in place.
        data: The whole decoded file.
    """
    saved = data.get(NAMED_KEY)
    if not isinstance(saved, dict):
        return
    for record in records:
        value = saved.get(record.id)
        record.named = value if isinstance(value, str) and value else None
