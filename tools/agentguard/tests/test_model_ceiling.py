"""Tests for the canonical model ceiling module: clamp, file reader, worktree lookup, copies."""

from pathlib import Path

import pytest

from agentguard import model_ceiling
from agentguard.model_ceiling import ceiling_file_for, clamp_model, read_ceiling

REPO_ROOT = Path(__file__).resolve().parents[3]
# Every tool that starts Claude holds a byte-identical copy (see the README table).
COPIES = (
    "tools/console/src/signal_console/models",
    "tools/jobhunt/src/jobhunt_tool/settings",
    "tools/mail-digest/src/mail_digest/models",
    "tools/analysis-chamber/src/analysis_chamber/agents/options",
    "tools/trading-desk/src/trading_desk/agents/runtime",
    "tools/audiohub/src/audiohub/kernel/dispatch",
    "tools/whiteboard/src/whiteboard/agent/models",
    "tools/scheduler/src/signal_scheduler/guards",
    "tools/sessions/src/claude_sessions/models",
    ".claude/skills/zerg/scripts",
)


@pytest.mark.parametrize(
    ("asked", "ceiling", "model", "words"),
    [
        ("opus", None, "opus", None),
        ("default", None, None, None),
        ("", None, None, None),
        ("haiku", "haiku", "haiku", None),
        ("sonnet", "haiku", "haiku", "asked for sonnet, capped at haiku"),
        ("opus", "sonnet", "sonnet", "asked for opus, capped at sonnet"),
        ("opus[1m]", "sonnet", "sonnet", "asked for opus[1m], capped at sonnet"),
        ("opusplan", "opus", "opusplan", None),
        ("claude-opus-5-5", "opus", "claude-opus-5-5", None),
        ("fable", "opus", "opus", "asked for fable, capped at opus"),
        ("best", "opus", "opus", "asked for best, capped at opus"),
        ("default", "sonnet", "sonnet", "asked for the default model, capped at sonnet"),
        ("best", "fable", "best", None),
        ("gpt-6", "opus", "opus", "asked for gpt-6, capped at opus"),
    ],
)
def test_clamp_model(asked, ceiling, model, words):
    capped = clamp_model(asked, ceiling)
    assert (capped.model, capped.words) == (model, words)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (None, None),
        (b'{"version":1,"highest":null}', None),
        (b'{"version":1,"highest":"sonnet"}', "sonnet"),
        (b'{"highest":" Opus "}', "opus"),
        (b'{"highest":"gpt"}', "sonnet"),
        (b"{}", "sonnet"),
        (b"[]", "sonnet"),
        (b"not json", "sonnet"),
        (b"\xff", "sonnet"),
        # An explicit id: pytest puts the id in an env var, which Windows caps at 32767 chars.
        pytest.param(b"[" * 100000, "sonnet", id="deeply-nested"),
    ],
)
def test_read_ceiling(tmp_path, content, expected):
    path = tmp_path / "model-ceiling.json"
    if content is not None:
        path.write_bytes(content)
    assert read_ceiling(path) == expected


def test_ceiling_file_for_a_worktree_reads_the_main_checkout(tmp_path):
    main = tmp_path / "main"
    gitdir = main / ".git" / "worktrees" / "wt"
    gitdir.mkdir(parents=True)
    worktree = main / ".claude" / "worktrees" / "wt"
    (worktree / "tools" / "x" / "src").mkdir(parents=True)
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")

    found = ceiling_file_for(worktree / "tools" / "x" / "src" / "m.py")

    assert found == (main / "tools" / "console" / ".state" / "model-ceiling.json").resolve()
    assert ceiling_file_for(tmp_path / "plain" / "m.py") is None


@pytest.mark.parametrize("folder", COPIES)
def test_copies_match_the_canonical_file(folder):
    copy = REPO_ROOT / folder / "model_ceiling.py"
    if not copy.exists():
        pytest.skip(f"{folder} has no copy yet")
    assert copy.read_bytes() == Path(model_ceiling.__file__).read_bytes()
