"""The "work" map of agents.json: what each agent's job is (session/work.py)."""

from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.daemon.session.work import Work

WORK_KEY = "work"


def work_map(records: list[SessionRecord]) -> dict[str, dict]:
    """The map to save: agent id to its Work, leaving out the blank ones."""
    return {r.id: saved for r in records if (saved := r.work.to_json())}


def load_work(records: list[SessionRecord], data: dict) -> None:
    """Put the saved jobs back on their records.

    Args:
        records: The loaded records; changed in place.
        data: The whole decoded file.
    """
    saved = data.get(WORK_KEY)
    if not isinstance(saved, dict):
        return
    for record in records:
        record.work = Work.from_json(saved.get(record.id))
