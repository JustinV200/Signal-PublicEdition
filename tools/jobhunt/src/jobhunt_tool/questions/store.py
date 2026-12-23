"""Reads and appends questions.jsonl (add and skip events), and reads applications.csv rows."""

import csv
import json
from pathlib import Path

from jobhunt_tool.questions.model import (
    ID_PATTERN,
    KINDS,
    MAX_FORM_OPTION_CHARS,
    MAX_FORM_OPTIONS,
)
from jobhunt_tool.questions.normalise import fits_choice, question_id


def _is_text_list(value: object, max_items: int, max_chars: int) -> bool:
    return (
        isinstance(value, list)
        and len(value) <= max_items
        and all(isinstance(v, str) and 0 < len(v) <= max_chars for v in value)
    )


def _is_good_add(row: dict) -> bool:
    """An add whose fields are the right type, its id matches its text and its kind fits."""
    texts = (row.get("at"), row.get("url"), row.get("company"), row.get("title"), row.get("text"))
    if not all(isinstance(t, str) and t for t in texts):
        return False
    kind, options, form = row.get("kind"), row.get("options"), row.get("form_options")
    if kind not in KINDS or not _is_text_list(form, MAX_FORM_OPTIONS, MAX_FORM_OPTION_CHARS):
        return False
    if not _is_text_list(options, MAX_FORM_OPTIONS, MAX_FORM_OPTION_CHARS):
        return False
    if (kind == "choice") != bool(options) or (options and not fits_choice(options)):
        return False
    row_id = row.get("id")
    return (
        isinstance(row_id, str)
        and bool(ID_PATTERN.match(row_id))
        and row_id == question_id(row["text"])
    )


def read_events(path: Path) -> tuple[list[dict], set[str], int]:
    """(add events, skipped urls, unreadable line count). A missing file reads as empty.

    A malformed line, an unknown op or a bad add is skipped and counted. A repeat of the
    same (url, id) add is ignored, the first one wins.
    """
    if not path.exists():
        return [], set(), 0
    adds: list[dict] = []
    seen: set[tuple[str, str]] = set()
    skipped: set[str] = set()
    unreadable = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise TypeError("not an object")
            if row.get("op") == "skip" and isinstance(row.get("url"), str) and row["url"]:
                skipped.add(row["url"])
            elif row.get("op") == "add" and _is_good_add(row):
                if (row["url"], row["id"]) not in seen:
                    seen.add((row["url"], row["id"]))
                    adds.append(row)
            else:
                unreadable += 1
        except (ValueError, TypeError):
            unreadable += 1
    return adds, skipped, unreadable


def append_events(path: Path, events: list[dict]) -> None:
    """Append events as JSON lines in one write call, creating the folder if needed."""
    if not events:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def read_rows(path: Path) -> tuple[list[dict], str | None]:
    """applications.csv as [{url, company, title, status}] (stripped), plus a read error.

    A csv error stops the read: the rows before it come back with
    "applications.csv line N: <error>". A missing file reads as ([], None).
    """
    if not path.exists():
        return [], None
    rows: list[dict] = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        try:
            for record in reader:
                rows.append(
                    {
                        key: (record.get(key) or "").strip()
                        for key in ("url", "company", "title", "status")
                    }
                )
        except csv.Error as err:
            return rows, f"applications.csv line {reader.line_num}: {err}"
    return rows, None
