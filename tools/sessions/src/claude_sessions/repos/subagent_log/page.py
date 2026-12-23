"""read_page: one bounded page of a subagent's log as transcript entries, read only.

Pages are byte windows of the `.jsonl` file (logs reach several MB), cut on line boundaries:
the first partial line of a window is dropped and a half-written last line is left for the
next read. Line 1 is the subagent's prompt; it is always returned as `prompt`, never as an entry.
"""

import json
from typing import Any

from claude_sessions.repos.claude_projects import ENCODING
from claude_sessions.repos.subagent_log.entries import entries_of
from claude_sessions.repos.subagent_log.find import SubagentLog

PAGE_BYTES = 192 * 1024
FIRST_LINE_MAX_BYTES = 64 * 1024
NEWLINE = b"\n"


def read_page(
    log: SubagentLog, *, after: int | None = None, before: int | None = None
) -> dict[str, Any]:
    """One page of the log.

    Args:
        log: The subagent's log (find_subagent_log).
        after: Read forward from this byte offset (a previous page's "end").
        before: Read the page that ends at this byte offset (a page's "start").
            With neither, the newest PAGE_BYTES.

    Returns:
        {"found", "kind", "description", "finished", "size", "start", "end", "has_earlier",
        "prompt", "entries"}; entries never include line 1.

    Raises:
        ValueError: Both or a negative offset given, or `after` is past the end of the file.
        OSError: The log can't be read.
    """
    if after is not None and before is not None:
        raise ValueError("give after or before, not both")
    if (after is not None and after < 0) or (before is not None and before < 0):
        raise ValueError("offsets can't be negative")
    with log.path.open("rb") as stream:
        size = stream.seek(0, 2)
        if after is not None and after > size:
            raise ValueError("the transcript was replaced; reload it")
        first_end, prompt = _first_line(stream, size)
        if after is not None:
            low, high = after, min(size, after + PAGE_BYTES)
        else:
            high = size if before is None else min(before, size)
            low = max(0, high - PAGE_BYTES)
        lines, start, end = _whole_lines(stream, low, high, size, is_forward=after is not None)
    entries: list[dict[str, Any]] = []
    for offset, raw in lines:
        record = _parse(raw)
        if offset >= first_end and record is not None:
            entries.extend(entries_of(record, offset))
    return {
        "found": True,
        "kind": log.kind,
        "description": log.description,
        "finished": log.is_finished,
        "size": size,
        "start": start,
        "end": end,
        "has_earlier": start > first_end,
        "prompt": prompt,
        "entries": entries,
    }


def _first_line(stream: Any, size: int) -> tuple[int, dict[str, Any] | None]:
    """Where line 1 ends, and its prompt entry (None if unreadable or over the size cap)."""
    stream.seek(0)
    head = stream.read(FIRST_LINE_MAX_BYTES)
    cut = head.find(NEWLINE)
    if cut < 0 and len(head) >= FIRST_LINE_MAX_BYTES:
        # shortcut: a first line over the cap shows no prompt; upgrade if one ever needs it.
        return _scan_for_newline(stream, size), None
    first_end = cut + 1 if cut >= 0 else len(head)  # No newline: one half-written line so far.
    record = _parse(head[:cut] if cut >= 0 else head)
    found = entries_of(record, 0) if record is not None else []
    return first_end, found[0] if found else None


def _scan_for_newline(stream: Any, size: int) -> int:
    """The offset just past the first newline after the cap, or the file size if there is none."""
    position = FIRST_LINE_MAX_BYTES
    stream.seek(position)
    while position < size:
        chunk = stream.read(FIRST_LINE_MAX_BYTES)
        if not chunk:
            break
        cut = chunk.find(NEWLINE)
        if cut >= 0:
            return position + cut + 1
        position += len(chunk)
    return size


def _whole_lines(
    stream: Any, low: int, high: int, size: int, *, is_forward: bool
) -> tuple[list[tuple[int, bytes]], int, int]:
    """The whole lines in [low, high): [(offset, bytes)], the first line's offset, the end."""
    # Start one byte early to learn whether low sits on a line start.
    early = max(0, low - 1)
    stream.seek(early)
    data = stream.read(high - early)
    is_boundary = low == 0 or data[:1] == NEWLINE
    if low > 0:
        data = data[1:]
    while is_forward and NEWLINE not in data and low + len(data) < size:
        data += stream.read(PAGE_BYTES)  # One line bigger than a page: read on to its end.
    if not is_forward and not is_boundary and NEWLINE not in data[:-1]:  # Bar its own end.
        # One line bigger than a page: read back to its start, or paging could never pass it.
        low, data = _extend_back(stream, low, data)
        is_boundary = True
    start = low
    if not is_boundary:
        cut = data.find(NEWLINE)
        dropped = len(data) if cut < 0 else cut + 1
        start, data = low + dropped, data[dropped:]
    lines: list[tuple[int, bytes]] = []
    offset = start
    for raw in data.split(NEWLINE):
        is_last = offset + len(raw) >= start + len(data)
        if is_last and (not raw or _parse(raw) is None):
            break  # Empty after the last newline, or half-written: left for the next read.
        lines.append((offset, raw))
        offset += len(raw) + 1
    return lines, start, min(offset, start + len(data))


def _extend_back(stream: Any, low: int, data: bytes) -> tuple[int, bytes]:
    """Prepend earlier bytes to data until a line start (or the file start); returns (low, data)."""
    while low > 0:
        step = min(PAGE_BYTES, low)
        stream.seek(low - step)
        chunk = stream.read(step)
        cut = chunk.rfind(NEWLINE)
        if cut >= 0:
            return low - step + cut + 1, chunk[cut + 1 :] + data
        low, data = low - step, chunk + data
    return low, data


def _parse(raw: bytes) -> dict[str, Any] | None:
    """A log line as a dict, or None when it isn't one (blank, half-written, odd)."""
    try:
        record = json.loads(raw.decode(ENCODING, errors="replace"))
    except ValueError:
        return None
    return record if isinstance(record, dict) else None
