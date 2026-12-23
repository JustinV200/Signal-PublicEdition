"""Stand-in signed records for the thread and render tests (just what the thread reads)."""

from types import SimpleNamespace


def rec(name, author, aseq, ts, item_type="chat"):
    """A record with a 64-char hash made from `name`. A test may set `body["head"]`."""
    body = {"type": item_type, "ts": ts, "aseq": aseq}
    return SimpleNamespace(hash=name.ljust(64, "0"), author=author, body=body)


def pair(name, author, aseq, ts, text="hi"):
    """A `(record, fields)` pair for a chat item."""
    return rec(name, author, aseq, ts), {"text": text}
