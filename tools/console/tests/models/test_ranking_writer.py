"""The ranking table: one line changes, and only when the page showed what's there."""

from pathlib import Path

import pytest

from signal_console.models import RankingError, RowChanged, confirm_row, read_rows, set_row

TABLE = (
    "# Ranking\n\n"
    "| Model id | Provider | Tier | Reason | Source | Status |\n"
    "|---|---|---|---|---|---|\n"
    "| `claude-opus-5-6` | Anthropic | 2 | carried over | url | agent-ranked |\n"
    "| `example-27b` (?) | Local | 5 | a guess | url | agent-ranked |\n"
    "\nAfter the table.\n"
)
OPUS_WAS = {"tier": 2, "reason": "carried over"}
LOCAL_WAS = {"tier": 5, "reason": "a guess"}


@pytest.fixture
def table(tmp_path: Path) -> Path:
    path = tmp_path / "model-ranking.md"
    path.write_bytes(TABLE.encode())
    return path


def _set(table: Path, model: str, tier: object, reason: object, was: object):
    return set_row(table, model, tier, reason, was, lock=table.parent / "models.lock")


def test_edit_changes_one_line(table: Path) -> None:
    row = _set(table, "example-27b", 4, "Passed 9 of 10", LOCAL_WAS)

    assert (row.tier, row.reason, row.status) == (4, "Passed 9 of 10", "confirmed")
    assert (
        table.read_bytes()
        == TABLE.replace(
            "| 5 | a guess | url | agent-ranked |", "| 4 | Passed 9 of 10 | url | confirmed |"
        ).encode()
    )


@pytest.mark.parametrize(
    ("model", "tier", "reason"),
    [
        ("example-27b", 4, "a | b"),
        ("example-27b", 4, "a\nb"),
        ("example-27b", 4, "  "),
        ("example-27b", 8, "r"),
        ("a|b", 4, "r"),
        ("a b", 4, "r"),
        ("claude-opus-5-6", 1, "r"),
    ],
)
def test_pipe_and_newline_refused(table: Path, model: str, tier: int, reason: str) -> None:
    with pytest.raises(RankingError):
        _set(table, model, tier, reason, LOCAL_WAS)
    assert table.read_bytes() == TABLE.encode()


def test_first_tier_adds_a_row(table: Path) -> None:
    _set(table, "gemma-4", 6, "tried it", None)

    added = "| `gemma-4` | Local | 6 | tried it | set by hand | confirmed |\n"
    assert table.read_bytes() == TABLE.replace("\n\nAfter", "\n" + added + "\nAfter").encode()


@pytest.mark.parametrize(
    ("model", "was"),
    [
        ("example-27b", {"tier": 4, "reason": "a guess"}),
        ("example-27b", None),
        ("gemma-4", LOCAL_WAS),
    ],
)
def test_changed_row_refused(table: Path, model: str, was: dict | None) -> None:
    with pytest.raises(RowChanged):
        _set(table, model, 3, "r", was)
    assert table.read_bytes() == TABLE.encode()


def test_no_tier_removes_the_row(table: Path) -> None:
    assert _set(table, "example-27b", None, None, LOCAL_WAS) is None

    assert list(read_rows(table)) == ["claude-opus-5-6"]
    assert table.read_bytes().count(b"\n") == TABLE.count("\n") - 1


def test_confirm_uses_the_row_id(table: Path) -> None:
    lock = table.parent / "models.lock"
    with pytest.raises(RowChanged):  # an alias has no row
        confirm_row(table, "opus", OPUS_WAS, lock=lock)

    confirm_row(table, "claude-opus-5-6", OPUS_WAS, lock=lock)

    assert (
        table.read_bytes()
        == TABLE.replace(
            "| url | agent-ranked |\n| `example", "| url | confirmed |\n| `example"
        ).encode()
    )


@pytest.mark.parametrize(
    "model", ["/home/me/m.gguf", "~/m.gguf", "./m.gguf", "C:\\models\\my model.gguf"]
)
def test_a_file_path_gets_no_tier(table: Path, model: str) -> None:
    with pytest.raises(RankingError, match="named by a file's path"):
        _set(table, model, 5, "a test", None)

    assert table.read_bytes() == TABLE.encode()
