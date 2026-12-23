"""Reports application records that no row in applications.csv names.

A run killed between sending an application and listing it leaves such a record, and the next
run could apply to that job again.
"""

import json
from collections.abc import Callable
from pathlib import Path

from signal_brief import NewEntry
from signal_jsonstate import write_json_atomic

# The brief's limit on an entry's detail.
MAX_DETAIL_CHARS = 600


def report_unlisted(
    job_search: Path,
    state_path: Path,
    log: Callable[[str], None],
    add_entry: Callable[[NewEntry], object],
) -> None:
    """Log and brief each unlisted record once.

    Raises what `add_entry` raises; nothing is saved then, so the next run tries again.
    """
    try:
        listed = (job_search / "applications.csv").read_text(encoding="utf-8-sig", errors="replace")
    except FileNotFoundError:
        listed = ""
    records = sorted(p.name for p in (job_search / "applications").glob("*.md"))
    reported = _reported(state_path)
    new = [name for name in records if name not in listed and name not in reported]
    if not new:
        return
    for name in new:
        log(f"record not in applications.csv: {name}")
    detail = "\n".join(new)
    if len(detail) > MAX_DETAIL_CHARS:
        detail = detail[: MAX_DETAIL_CHARS - 1] + "…"
    title = f"{len(new)} job applications may have been submitted but aren't in the list"
    # Untrusted: the names are made from job sites' company and title words.
    add_entry(NewEntry("heads_up", title, detail=detail, source="jobhunt", untrusted=True))
    write_json_atomic(state_path, sorted({*reported, *new}))


def _reported(state_path: Path) -> set[str]:
    """Names already reported. A missing or broken file reports them again, which is harmless."""
    try:
        names = json.loads(state_path.read_bytes())
    except (FileNotFoundError, ValueError):
        return set()
    return {n for n in names if isinstance(n, str)} if isinstance(names, list) else set()
