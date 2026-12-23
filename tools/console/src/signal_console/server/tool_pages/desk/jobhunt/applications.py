"""The job runner's applications.csv, read for the page: the newest rows and counts.

Pure apart from reading the one file. Nothing is written. A row the csv module can't parse
stops the read; the rows before it are kept and the error says which line.
"""

import csv
from datetime import date, timedelta
from pathlib import Path
from typing import Any

MAX_ROWS = 200
MAX_NOTES_CHARS = 1000
LAST_DAYS = 7
FIELDS = ("date", "company", "title", "location", "url", "ats", "status", "notes")
# The kinds the page counts, in the order it words them.
KINDS = ("applied", "partial", "flagged", "skipped", "failed", "needs-info")
LINK_STARTS = ("https://", "http://")


def kind_of(status: str) -> str | None:
    """The counted kind of a status (`skipped-captcha` is `skipped`), or None for any other."""
    kind = status.split("-", 1)[0] if status.startswith(("skipped-", "flagged-")) else status
    return kind if kind in KINDS else None


def _row(record: list[str], header: list[str]) -> dict[str, Any]:
    """One CSV record as the page's row: allowlisted fields, a link only when http(s)."""
    cells = dict(zip(header, record, strict=False))
    row: dict[str, Any] = {name: cells.get(name, "").strip() for name in FIELDS}
    row["notes"] = row["notes"][:MAX_NOTES_CHARS]
    row["url"] = row["url"] if row["url"].startswith(LINK_STARTS) else None
    return row


def _parse(path: Path) -> tuple[list[dict[str, Any]], str | None]:
    """(every row in file order, an error or None)."""
    rows: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            try:
                header = next(reader, [])
                for record in reader:
                    if any(record):
                        rows.append(_row(record, header))
            except csv.Error as error:
                return rows, f"applications.csv couldn't be read (line {reader.line_num}: {error})"
    except FileNotFoundError:
        return [], None
    except (OSError, UnicodeDecodeError) as error:
        return rows, f"applications.csv couldn't be read ({error})"
    return rows, None


def read_applications(path: Path, today: date) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The view's `applications` block, and every parsed row in file order (for activity).

    The block: the newest MAX_ROWS rows (newest date first, later file position first on a
    tie), the total, today's applied count, the last 7 days by kind and any read error.
    """
    rows, error = _parse(path)
    today_text = today.isoformat()
    since = (today - timedelta(days=LAST_DAYS - 1)).isoformat()
    counts = dict.fromkeys(KINDS, 0)
    for row in rows:
        kind = kind_of(row["status"])
        if kind and since <= row["date"] <= today_text:
            counts[kind] += 1
    ranked = sorted(enumerate(rows), key=lambda pair: (pair[1]["date"], pair[0]), reverse=True)
    block = {
        "rows": [row for _, row in ranked[:MAX_ROWS]],
        "total": len(rows),
        "applied_today": sum(
            1 for r in rows if r["date"] == today_text and r["status"] == "applied"
        ),
        "last7": {kind: n for kind, n in counts.items() if n},
        "error": error,
    }
    return block, rows
