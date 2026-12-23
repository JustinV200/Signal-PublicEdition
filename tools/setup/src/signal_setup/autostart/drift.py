"""Spot a task whose live time no longer matches its tool's settings file (sched-groups plan, S2).

`setup autostart` rows carry the words as `outside`: someone changed the task by hand in Task
Scheduler, so the settings file (the owner, owner.py) and the task disagree. Nothing is fixed here;
the Scheduler page shows the words and Edit and Save sets one time everywhere. Windows only: on
Linux `set --when` still edits just the live unit (edit.py), so the two can differ by design.
"""

from pathlib import Path

from signal_setup import platforms, registry, settings
from signal_setup.registry import Autostart


def _saved_when(root: Path, entry: Autostart) -> list[str] | int | None:
    """The settings file's times (sorted) or interval, or None when it can't be read."""
    try:
        schema = settings.load(registry.by_id(entry.tool).id)
        if schema is None:
            return None
        value = settings.current(root, settings.find(root, schema, entry.when_setting))
    except (KeyError, ValueError, OSError):
        return None
    if isinstance(value, list) and all(isinstance(t, str) for t in value):
        return sorted(set(value))
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def outside_words(root: Path, entry: Autostart, live_when: dict | None) -> str | None:
    """Words when the live task's time differs from the tool's settings, else None.

    Only on Windows, for an entry with `when_setting` and a daily or interval `live_when`. Times
    compare as sorted sets of HH:MM. A settings file that doesn't exist yet, or a setting that
    can't be read, gives None (no claim without both sides).
    e.g. "Task Scheduler runs it at 07:30; Signal's settings say 07:00"
         "Task Scheduler runs it every 45 minutes; Signal's settings say every 30 minutes"
    """
    kind = (live_when or {}).get("kind")
    # The same guard edit.py uses to write the settings file: elsewhere there is no owner file.
    if not (entry.when_setting and platforms.current() == platforms.WINDOWS):
        return None
    if kind not in ("daily", "interval"):
        return None
    saved = _saved_when(root, entry)
    if kind == "daily" and isinstance(saved, list):
        live = sorted(set(live_when["times"]))
        if live != saved:
            return (
                f"Task Scheduler runs it at {', '.join(live)}; "
                f"Signal's settings say {', '.join(saved)}"
            )
    if kind == "interval" and isinstance(saved, int) and live_when["minutes"] != saved:
        return (
            f"Task Scheduler runs it every {live_when['minutes']} minutes; "
            f"Signal's settings say every {saved} minutes"
        )
    return None
