"""The "model_why" map of agents.json: why each agent runs on its model."""

from claude_sessions.daemon.session.record import SessionRecord

MODEL_WHY_KEY = "model_why"


def model_why_map(records: list[SessionRecord]) -> dict[str, str]:
    """The map to save: agent id to the sentence."""
    return {r.id: r.model_why for r in records if r.model_why is not None}


def load_model_why(records: list[SessionRecord], data: dict) -> None:
    """Put the saved sentences back on their records; anything that isn't text is dropped.

    Args:
        records: The loaded records; changed in place.
        data: The whole decoded file.
    """
    saved = data.get(MODEL_WHY_KEY)
    if not isinstance(saved, dict):
        return
    for record in records:
        value = saved.get(record.id)
        record.model_why = value if isinstance(value, str) else None
