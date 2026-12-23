"""Which chats are left out."""

import json
import os
from datetime import datetime, timedelta

from signal_backup.parts.lean import chat_patterns

NOW = datetime(2026, 12, 20, 9, 0).astimezone()


def _chat(path, age_days: int, lines: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(f"{x if isinstance(x, str) else json.dumps(x)}\n" for x in lines)
    path.write_text(text, encoding="utf-8")
    when = (NOW - timedelta(days=age_days)).timestamp()
    os.utime(path, (when, when))


def test_chats_kept_or_left_out(tmp_path):
    checkout = tmp_path / "Signal"
    main, other = str(checkout), str(tmp_path / "elsewhere")

    def start(entrypoint, cwd):
        return [{"type": "mode"}, "not json", "[1]", {"entrypoint": entrypoint, "cwd": cwd}]

    # name: (age in days, lines, left out)
    cases = {
        "by-hand": (1, start("claude-vscode", other), False),
        "by-hand-old": (15, start("cli", other), True),
        "tool-elsewhere": (1, start("sdk-py", other), True),
        "print-elsewhere": (1, start("sdk-cli", other), True),
        "main": (13, start("sdk-py", main), False),
        "main-old": (15, start("sdk-py", main), True),
        "new-kind": (1, start("sdk-new", other), False),
        "no-cwd": (1, [{"entrypoint": "sdk-py"}], False),
        "no-entrypoint": (1, [{"cwd": other}], False),
        "empty": (1, [], False),
        "too-far-down": (1, [{"type": "x"}] * 50 + start("sdk-py", other), False),
    }
    projects = tmp_path / "projects"
    for name, (age, lines, _) in cases.items():
        _chat(projects / "mixed" / f"{name}.jsonl", age, lines)
    _chat(projects / "mixed" / "memory" / "notes.jsonl", 99, [])  # not a chat
    _chat(projects / "all-old" / "a.jsonl", 20, [])
    _chat(projects / "all-old" / "b.jsonl", 30, [])
    (projects / "mixed" / "unreadable.jsonl").mkdir()  # can't be opened

    found = set(chat_patterns(projects, checkout, 14, NOW))

    expected = {str(projects / "mixed" / f"{name}.jsonl") for name, c in cases.items() if c[2]}
    assert found == expected | {str(projects / "all-old" / "*.jsonl")}
    every = {str(projects / folder / "*.jsonl") for folder in ("all-old",)}
    assert every <= set(chat_patterns(projects, checkout, 0, NOW))
    assert str(projects / "mixed" / "by-hand.jsonl") in chat_patterns(projects, checkout, 0, NOW)
