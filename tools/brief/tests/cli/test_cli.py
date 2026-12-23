"""Tests for the `brief` command line."""

import json

import pytest
from signal_brief import BRIEF_TAG, away_on, current_entries, resolve_entry
from support import at, log, make_paths

from brief_tool import cli, upkeep_cli, waits_cli
from brief_tool.mcp_server import AwayTools


def test_show_plain_piped_prints_no_frame(tmp_path, monkeypatch, capsys) -> None:
    paths = make_paths(tmp_path)
    log(paths, "new", "Lab grades posted", at(20, 9))
    monkeypatch.setattr(cli, "BriefPaths", lambda: paths)

    with pytest.raises(SystemExit) as exited:
        cli.main(["show", "--plain"])  # capsys's stdout isn't a TTY, like a pipe

    out = capsys.readouterr().out
    assert exited.value.code == 0
    assert "Lab grades posted" in out and BRIEF_TAG not in out


@pytest.mark.parametrize(
    ("title", "exit_code", "entries"),
    [("Full auto ran Bash", 0, 1), ("bad\ttitle", cli.EXIT_FAILED, 0)],
)
def test_log_appends_a_valid_entry_and_refuses_a_bad_one(
    tmp_path, monkeypatch, title, exit_code, entries
) -> None:
    paths = make_paths(tmp_path)
    monkeypatch.setattr(cli, "BriefPaths", lambda: paths)
    argv = ["log", "done", title, "--priority", "low", "--source", "sessions", "--untrusted"]

    with pytest.raises(SystemExit) as exited:
        cli.main(argv)

    assert exited.value.code == exit_code
    logged = current_entries(paths) if paths.events.exists() else []
    assert len(logged) == entries
    assert all(entry.content.untrusted and entry.content.source == "sessions" for entry in logged)


UNDO = json.dumps({"tool": "mcp__sessions__resume_session", "args": {"claude_session_id": "c1"}})


@pytest.mark.parametrize(
    ("extra", "exit_code", "entries"),
    [
        (["--undo", UNDO], 0, 1),
        ([], cli.EXIT_FAILED, 0),  # a decision needs an undo
        (["--undo", UNDO, "--untrusted"], cli.EXIT_FAILED, 0),
        (["--undo", "{not json"], cli.EXIT_FAILED, 0),
    ],
)
def test_log_decision_needs_a_valid_trusted_undo(
    tmp_path, monkeypatch, extra, exit_code, entries
) -> None:
    paths = make_paths(tmp_path)
    monkeypatch.setattr(cli, "BriefPaths", lambda: paths)

    with pytest.raises(SystemExit) as exited:
        cli.main(["log", "decision", "Closed manager x", *extra])

    assert exited.value.code == exit_code
    logged = current_entries(paths) if paths.events.exists() else []
    assert len(logged) == entries
    assert all(entry.content.undo is not None for entry in logged)


def test_waits_json_lists_open_waits_with_their_logger(tmp_path, monkeypatch, capsys) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "Review PR 41", at(20, 9), logger="s-1")
    log(paths, "waiting", "Old question", at(20, 9), logger="s-2")
    log(paths, "waiting", "Ancient ask", at(1, 9), logger="s-3")  # stale, still open
    log(paths, "done", "Not a wait", at(20, 9))
    resolve_entry(paths, "W2", at(20, 9))
    monkeypatch.setattr(waits_cli, "BriefPaths", lambda: paths)
    monkeypatch.setattr(waits_cli, "local_now", lambda: at(20, 10))

    with pytest.raises(SystemExit) as exited:
        cli.main(["waits", "--json"])

    assert exited.value.code == 0
    open_waits = json.loads(capsys.readouterr().out)
    assert {w["ref"]: w["logger"] for w in open_waits} == {"W1": "s-1", "W3": "s-3"}


@pytest.mark.parametrize("as_json", [True, False])
def test_away_status_prints_json_with_the_flag_and_words_without(
    tmp_path, monkeypatch, capsys, as_json
) -> None:
    paths = make_paths(tmp_path)
    away_on(paths, at(20, 9), at(22, 18), "at the cabin")
    monkeypatch.setattr(cli, "BriefPaths", lambda: paths)
    monkeypatch.setattr(cli, "local_now", lambda: at(20, 10))
    monkeypatch.setattr(cli, "AwayTools", lambda p: AwayTools(p, clock=lambda: at(20, 10)))

    with pytest.raises(SystemExit) as exited:
        cli.main(["away", "status", "--json"] if as_json else ["away", "status"])

    out = capsys.readouterr().out
    assert exited.value.code == 0
    if as_json:
        assert json.loads(out) == {
            "state": "away",
            "away_mode": True,
            "ends_at": at(22, 18).isoformat(),
            "end_given": True,
        }
    else:
        assert out.startswith("The owner is away") and "away_mode" not in out


def _patch_upkeep(monkeypatch, paths) -> None:
    monkeypatch.setattr(upkeep_cli, "BriefPaths", lambda: paths)
    monkeypatch.setattr(upkeep_cli, "local_now", lambda: at(20, 10))


def test_cleanup_dry_run_writes_nothing_and_apply_logs_a_decision(
    tmp_path, monkeypatch, capsys
) -> None:
    paths = make_paths(tmp_path)
    for day in (3, 4, 5):
        log(paths, "waiting", f"Digest 2026-12-0{day}", at(20, 9))
    _patch_upkeep(monkeypatch, paths)
    before = paths.events.read_bytes()

    with pytest.raises(SystemExit):
        cli.main(["cleanup"])
    assert "needs you: 3 -> 1" in capsys.readouterr().out
    assert paths.events.read_bytes() == before

    with pytest.raises(SystemExit):
        cli.main(["cleanup", "--apply"])
    assert "Logged D1" in capsys.readouterr().out


def test_merge_prints_the_op_and_revert_splits(tmp_path, monkeypatch, capsys) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "Review PR 41", at(20, 9))
    log(paths, "waiting", "Console PR needs you", at(20, 9))
    _patch_upkeep(monkeypatch, paths)

    with pytest.raises(SystemExit):
        cli.main(["merge", "W1", "W2"])
    out = capsys.readouterr().out
    op = out.split("(")[1].split(")")[0]
    assert out.startswith("Merged W1, W2 into W3") and op.startswith("op-")

    with pytest.raises(SystemExit):
        cli.main(["revert", op])
    assert "Reopened 2" in capsys.readouterr().out
    assert [e.resolved for e in current_entries(paths)] == [False, False, True]


def test_stale_piped_is_framed(tmp_path, monkeypatch, capsys) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "Old ask", at(1, 9))
    _patch_upkeep(monkeypatch, paths)

    with pytest.raises(SystemExit):
        cli.main(["stale"])  # capsys's stdout isn't a TTY, like a pipe

    out = capsys.readouterr().out
    assert BRIEF_TAG in out and "W1" in out and "stale waits" in out
