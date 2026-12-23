"""The snapshot the console holds of setup's status and scheduled tasks, and its saved form.

The saved form is the console's own file, so it is validated on load: anything that isn't the
expected shape reads as "no saved snapshot" and the console just reads fresh.
"""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StatusSnapshot:
    """One read of setup's status and scheduled tasks.

    Attributes:
        rows: `setup status --json`'s rows (every tool).
        autostart: `setup autostart`'s rows (every scheduled task).
        autostart_error: Why the task list couldn't be read, or None.
        checked_at: When it was read (ISO, UTC).
    """

    rows: list[dict[str, Any]]
    autostart: list[dict[str, Any]]
    autostart_error: str | None
    checked_at: str


def to_json(snapshot: StatusSnapshot) -> dict[str, Any]:
    """The snapshot as the saved file's JSON object."""
    return {
        "status": snapshot.rows,
        "autostart": snapshot.autostart,
        "autostartError": snapshot.autostart_error,
        "checkedAt": snapshot.checked_at,
    }


def from_json(raw: dict[str, Any]) -> StatusSnapshot | None:
    """The snapshot a saved file holds, or None when it isn't the expected shape."""
    status, autostart = raw.get("status"), raw.get("autostart")
    error, checked_at = raw.get("autostartError"), raw.get("checkedAt")
    if not isinstance(status, list) or not all(
        isinstance(row, dict) and isinstance(row.get("id"), str) for row in status
    ):
        return None
    if not isinstance(autostart, list) or not all(isinstance(row, dict) for row in autostart):
        return None
    if not isinstance(checked_at, str) or not (error is None or isinstance(error, str)):
        return None
    return StatusSnapshot(status, autostart, error, checked_at)
